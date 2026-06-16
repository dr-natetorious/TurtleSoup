"""
Runs API: start pipeline runs and stream events via SSE.
"""
from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncGenerator
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import AsyncSessionLocal, get_db
from ..discovery import registry
from ..executor import PipelineExecutor
from ..models import Pipeline, Run, RunEvent
from ..schemas import RunCreate, RunEventSchema, RunResponse

router = APIRouter(prefix="/api/runs", tags=["runs"])

# Module-level dict of run_id -> asyncio.Queue for live SSE streaming
_run_queues: dict[str, asyncio.Queue] = {}  # type: ignore[type-arg]


def _now() -> datetime:
    return datetime.now(timezone.utc)


@router.post("", response_model=RunResponse, status_code=201)
async def start_run(
    body: RunCreate,
    db: AsyncSession = Depends(get_db),
) -> Run:
    # Validate pipeline if provided
    if body.pipeline_id is not None:
        pipeline = await db.get(Pipeline, body.pipeline_id)
        if pipeline is None:
            raise HTTPException(status_code=404, detail="Pipeline not found")

    # Resolve stage order: prefer explicit list from request, else full registry A-Z
    if body.stages:
        stage_metas = []
        for fn_name in body.stages:
            meta = registry.get(fn_name)
            if meta is not None:
                stage_metas.append(meta)
            # unknown stage names are silently skipped (dropped nodes)
    else:
        stage_metas = sorted(registry.values(), key=lambda m: m.fn_name)

    if not stage_metas:
        raise HTTPException(status_code=422, detail="No valid stages to run")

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

    # Create queue for SSE streaming
    queue: asyncio.Queue = asyncio.Queue()  # type: ignore[type-arg]
    _run_queues[run_id] = queue

    # Parse initial input (JSON string → Python value)
    import json as _json
    initial_input = None
    if body.initial_input is not None:
        try:
            initial_input = _json.loads(body.initial_input)
        except Exception:
            initial_input = body.initial_input  # treat as raw string

    # Launch executor as background task
    async def _run_executor() -> None:
        async with AsyncSessionLocal() as bg_db:
            executor = PipelineExecutor()
            try:
                await executor.run(
                    pipeline_id=body.pipeline_id,
                    run_id=run_id,
                    stages=stage_metas,
                    event_queue=queue,
                    db=bg_db,
                    initial_input=initial_input,
                )
            except Exception as exc:
                await queue.put({"event_type": "pipeline_failed", "run_id": run_id, "error": str(exc), "ts": _now().isoformat()})
                await queue.put(None)
            finally:
                # Keep queue alive briefly then clean up
                pass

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
            # Live streaming via queue
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=30.0)
                except asyncio.TimeoutError:
                    # Send keepalive comment
                    yield ": keepalive\n\n"
                    continue

                if event is None:
                    # Executor finished
                    break

                yield f"data: {json.dumps(event)}\n\n"

                # Check if terminal event (use event_type key, consistent with executor)
                if event.get("event_type") in ("pipeline_completed", "pipeline_failed"):
                    break
        else:
            # Replay from DB (run already finished)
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
                        "event_type": evt.event_type,  # consistent key name
                        "run_id": run_id,
                        "stage_id": evt.stage_id,
                        "ts": evt.ts.isoformat(),
                        **payload,
                    }
                    yield f"data: {json.dumps(data)}\n\n"
                    await asyncio.sleep(0)  # yield control

        # Clean up queue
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
