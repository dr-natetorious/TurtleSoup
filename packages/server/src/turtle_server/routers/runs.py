"""
Runs API: start pipeline runs and stream events via SSE.
"""
from __future__ import annotations

import asyncio
import inspect
import json
import uuid
from collections.abc import AsyncGenerator
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import AsyncSessionLocal, get_db
from ..decorators import Context, pipeline as _pipeline_obj
from ..executor import PipelineExecutor
from ..models import Pipeline, Run, RunEvent
from ..schemas import RunCreate, RunEventSchema, RunResponse

router = APIRouter(prefix="/api/runs", tags=["runs"])

# Module-level dict of run_id -> asyncio.Queue for live SSE streaming
_run_queues: dict[str, asyncio.Queue] = {}  # type: ignore[type-arg]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _load_pipeline_dag(fn_name: str, file_path: str) -> Context:
    """Execute pipeline.py with all registered stage refs injected as globals.

    The pipeline function is called with an empty Context() to build the DAG at
    load time — no real data is processed. Returns the resulting Context (DAG).
    """
    from ..discovery import callables

    source = Path(file_path).read_text()

    # Inject all registered stages as bare names + pipeline utility object
    exec_globals: dict = dict(callables)
    exec_globals["pipeline"] = _pipeline_obj
    exec_globals["__builtins__"] = __builtins__

    exec(compile(source, file_path, "exec"), exec_globals)

    fn = exec_globals.get(fn_name)
    if fn is None or not getattr(fn, "_is_pipeline", False):
        return Context()

    # Support both `def flow():` (no data param) and `def flow(data):` styles
    params = list(inspect.signature(fn).parameters.values())
    result = fn(Context()) if params else fn()
    if isinstance(result, Context):
        return result
    # Single stage returned directly (no >> operator used)
    from ..decorators import _StageRef
    if isinstance(result, _StageRef):
        return Context([result])
    return Context()


@router.post("", response_model=RunResponse, status_code=201)
async def start_run(
    body: RunCreate,
    db: AsyncSession = Depends(get_db),
) -> Run:
    if body.pipeline_id is None:
        raise HTTPException(status_code=422, detail="pipeline_id is required")

    pipeline = await db.get(Pipeline, body.pipeline_id)
    if pipeline is None:
        raise HTTPException(status_code=404, detail="Pipeline not found")

    py_path = Path(pipeline.file_path)
    if not py_path.exists():
        raise HTTPException(
            status_code=422,
            detail=f"Pipeline file not found: {pipeline.file_path}",
        )

    ctx = _load_pipeline_dag(pipeline.name, pipeline.file_path)
    if not ctx.nodes:
        raise HTTPException(status_code=422, detail="Pipeline defines no stages")

    run_id = str(uuid.uuid4())
    now = _now()
    run = Run(
        id=run_id,
        pipeline_id=body.pipeline_id,
        status="pending",
        started_at=None,
        completed_at=None,
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)

    queue: asyncio.Queue = asyncio.Queue()  # type: ignore[type-arg]
    _run_queues[run_id] = queue

    import json as _json
    initial_input = None
    if body.initial_input is not None:
        try:
            initial_input = _json.loads(body.initial_input)
        except Exception:
            initial_input = body.initial_input

    async def _run_executor() -> None:
        async with AsyncSessionLocal() as bg_db:
            executor = PipelineExecutor()
            try:
                await executor.run(
                    pipeline_id=body.pipeline_id,
                    run_id=run_id,
                    ctx=ctx,
                    event_queue=queue,
                    db=bg_db,
                    initial_input=initial_input,
                )
            except Exception as exc:
                await queue.put({
                    "event_type": "pipeline_failed",
                    "run_id": run_id,
                    "error": str(exc),
                    "ts": _now().isoformat(),
                })
                await queue.put(None)

    asyncio.create_task(_run_executor())

    return run


@router.get("/{run_id}", response_model=RunResponse)
async def get_run(
    run_id: str,
    db: AsyncSession = Depends(get_db),
) -> Run:
    run = await db.get(Run, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


@router.get("/{run_id}/events")
async def stream_run_events(
    run_id: str,
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """SSE stream of run events. Streams live from queue or replays from DB."""
    run = await db.get(Run, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")

    async def event_generator() -> AsyncGenerator[str, None]:
        queue = _run_queues.get(run_id)

        if queue is not None:
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=30.0)
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
                    continue

                if event is None:
                    break

                yield f"data: {json.dumps(event)}\n\n"

                if event.get("event_type") in ("pipeline_completed", "pipeline_failed"):
                    break
        else:
            async with AsyncSessionLocal() as replay_db:
                result = await replay_db.execute(
                    select(RunEvent)
                    .where(RunEvent.run_id == run_id)
                    .order_by(RunEvent.seq)
                )
                events = result.scalars().all()
                for evt in events:
                    payload = json.loads(evt.payload)
                    data = {
                        "event_type": evt.event_type,
                        "run_id": run_id,
                        "stage_id": evt.stage_id,
                        "ts": evt.ts.isoformat(),
                        **payload,
                    }
                    yield f"data: {json.dumps(data)}\n\n"
                    await asyncio.sleep(0)

        if run_id in _run_queues:
            del _run_queues[run_id]

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
