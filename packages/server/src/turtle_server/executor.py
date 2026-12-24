"""
Pipeline executor: walks a Context DAG, runs stages in order, chains outputs,
streams SSE events. MergeNode branches run concurrently via asyncio.gather.
"""
from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime, timezone
from typing import Any, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from .decorators import Context, MergeNode, _StageRef
from .models import Run, RunEvent
from .scheduler import get_scheduler


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _ts() -> str:
    return _now().isoformat()


class _StageError(Exception):
    """Raised by _run_stage on failure; caught by run() to set pipeline status."""
    pass


class PipelineExecutor:
    async def run(
        self,
        run_id: str,
        ctx: Context,
        event_queue: asyncio.Queue,  # type: ignore[type-arg]
        db: AsyncSession,
        pipeline_id: str | None = None,
        initial_input: Any = None,
    ) -> None:
        seq = 0
        # Lock serializes DB writes so parallel branches don't conflict on the session
        db_lock = asyncio.Lock()

        async def emit(
            event_type: str,
            stage_id: str | None = None,
            payload: dict | None = None,
        ) -> None:
            nonlocal seq
            payload = payload or {}
            event = {
                "event_type": event_type,
                "run_id": run_id,
                "stage_id": stage_id,
                "ts": _ts(),
                **payload,
            }
            await event_queue.put(event)
            async with db_lock:
                db.add(RunEvent(
                    run_id=run_id,
                    seq=seq,
                    event_type=event_type,
                    stage_id=stage_id,
                    payload=json.dumps(payload),
                    ts=_now(),
                ))
                await db.commit()
                seq += 1

        run = await db.get(Run, run_id)
        if run is None:
            return
        run.status = "running"
        run.started_at = _now()
        await db.commit()

        await emit("pipeline_started", payload={"pipeline_id": pipeline_id})

        pipeline_start = time.monotonic()
        pipeline_failed = False
        final_value: Any = initial_input

        try:
            final_value = await self._run_context(ctx, initial_input, emit)
        except _StageError:
            pipeline_failed = True

        total = round(time.monotonic() - pipeline_start, 3)
        run = await db.get(Run, run_id)
        if run is None:
            return

        if pipeline_failed:
            run.status = "failed"
            run.completed_at = _now()
            await db.commit()
            await emit("pipeline_failed", payload={
                "error": "One or more stages failed",
                "duration_s": total,
            })
        else:
            run.status = "completed"
            run.completed_at = _now()
            await db.commit()
            await emit("pipeline_completed", payload={
                "duration_s": total,
                "final_output": _preview(final_value),
            })

        await event_queue.put(None)

    async def _run_context(
        self,
        ctx: Context,
        current_value: Any,
        emit: Callable,
    ) -> Any:
        for node in ctx.nodes:
            if isinstance(node, _StageRef):
                current_value = await self._run_stage(node, current_value, emit)
            elif isinstance(node, MergeNode):
                # Fan-out: all branches receive the same current_value concurrently
                results = await asyncio.gather(*[
                    self._run_context(branch, current_value, emit)
                    for branch in node.branches
                ])
                # Fan-in: next stage receives list of branch outputs
                current_value = list(results)
        return current_value

    async def _run_stage(
        self,
        node: _StageRef,
        current_value: Any,
        emit: Callable,
    ) -> Any:
        meta = node._stage_meta
        await emit("stage_started", stage_id=meta.fn_name, payload={
            "compute": meta.compute,
            "compute_target": meta.compute_target,
        })

        stage_start = time.monotonic()
        success = False
        last_error = ""
        result: Any = current_value

        for _attempt in range(max(1, meta.retry)):
            try:
                if meta.compute in ("mcp", "agent", "llm"):
                    await emit("stage_progress", stage_id=meta.fn_name, payload={
                        "message": f"[stub] {meta.compute}:{meta.compute_target} — not yet wired",
                        "elapsed_s": round(time.monotonic() - stage_start, 2),
                    })
                    await asyncio.sleep(0.05)
                    result = current_value
                    success = True
                    break
                elif meta.compute == "approve":
                    await asyncio.sleep(0.01)
                    result = current_value
                    success = True
                    break
                else:
                    sched = get_scheduler()
                    slot_ctx = sched.slot(meta.compute_target) if sched else None
                    if slot_ctx:
                        await slot_ctx.__aenter__()
                    try:
                        if current_value is not None:
                            result = await asyncio.wait_for(
                                asyncio.to_thread(node, current_value),
                                timeout=meta.timeout_s,
                            )
                        else:
                            result = await asyncio.wait_for(
                                asyncio.to_thread(node),
                                timeout=meta.timeout_s,
                            )
                    finally:
                        if slot_ctx:
                            await slot_ctx.__aexit__(None, None, None)
                    success = True
                    break

            except asyncio.TimeoutError:
                last_error = f"timed out after {meta.timeout_s}s"
            except TypeError as exc:
                # Stage doesn't accept current value — try alternate call forms
                try:
                    if current_value is not None:
                        # Stage doesn't take the chained value → call as source stage
                        result = await asyncio.to_thread(node)
                    else:
                        # No input but stage needs an arg → seed with empty string
                        result = await asyncio.to_thread(node, "")
                    success = True
                    break
                except Exception:
                    last_error = str(exc)
            except Exception as exc:
                last_error = str(exc)

        duration = round(time.monotonic() - stage_start, 3)
        if success:
            await emit("stage_completed", stage_id=meta.fn_name, payload={
                "duration_s": duration,
                "output_type": meta.output_type,
                "output_preview": _preview(result),
            })
            return result
        else:
            await emit("stage_failed", stage_id=meta.fn_name, payload={
                "error": last_error,
                "duration_s": duration,
            })
            raise _StageError()


def _preview(value: Any) -> str:
    """Compact string representation of a stage output for the UI."""
    if value is None:
        return "null"
    s = str(value)
    return s[:200] + "…" if len(s) > 200 else s
