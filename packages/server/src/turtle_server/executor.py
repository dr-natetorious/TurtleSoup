"""
Pipeline executor: runs stages in order, chains outputs to inputs, streams events.
"""
from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from .decorators import StageMeta
from .models import Run, RunEvent


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _ts() -> str:
    return _now().isoformat()


class PipelineExecutor:
    async def run(
        self,
        run_id: str,
        stages: list[StageMeta],
        event_queue: asyncio.Queue,  # type: ignore[type-arg]
        db: AsyncSession,
        pipeline_id: str | None = None,
        initial_input: Any = None,
    ) -> None:
        seq = 0

        async def emit(
            event_type: str,
            stage_id: str | None = None,
            payload: dict | None = None,
        ) -> None:
            nonlocal seq
            payload = payload or {}
            event = {
                "event_type": event_type,  # matches RunEvent.event_type and frontend RunEvent.event_type
                "run_id": run_id,
                "stage_id": stage_id,
                "ts": _ts(),
                **payload,
            }
            await event_queue.put(event)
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

        from . import discovery  # avoid circular import at module level

        current_value: Any = initial_input
        pipeline_start = time.monotonic()
        pipeline_failed = False

        for meta in stages:
            fn = discovery.callables.get(meta.fn_name)
            if fn is None:
                await emit("stage_failed", stage_id=meta.fn_name, payload={
                    "error": f"Stage '{meta.fn_name}' not found in registry",
                    "duration_s": 0.0,
                })
                pipeline_failed = True
                break

            await emit("stage_started", stage_id=meta.fn_name, payload={
                "compute": meta.compute,
                "compute_target": meta.compute_target,
            })

            stage_start = time.monotonic()
            success = False
            last_error = ""

            for attempt in range(max(1, meta.retry)):
                try:
                    if meta.compute in ("mcp", "agent", "llm"):
                        # Placeholder — emit progress and skip
                        await emit("stage_progress", stage_id=meta.fn_name, payload={
                            "message": f"[stub] {meta.compute}:{meta.compute_target} — not yet wired",
                            "elapsed_s": round(time.monotonic() - stage_start, 2),
                        })
                        await asyncio.sleep(0.05)
                        success = True
                        break
                    elif meta.compute == "approve":
                        await asyncio.sleep(0.01)
                        success = True
                        break
                    else:
                        # cpu / gpu — call the real function
                        if current_value is not None:
                            result = await asyncio.wait_for(
                                asyncio.to_thread(fn, current_value),
                                timeout=meta.timeout_s,
                            )
                        else:
                            result = await asyncio.wait_for(
                                asyncio.to_thread(fn),
                                timeout=meta.timeout_s,
                            )
                        current_value = result
                        success = True
                        break

                except asyncio.TimeoutError:
                    last_error = f"timed out after {meta.timeout_s}s"
                except TypeError as exc:
                    # Type mismatch between stages — try calling with no args
                    try:
                        result = await asyncio.to_thread(fn)
                        current_value = result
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
                    "output_preview": _preview(current_value),
                })
            else:
                await emit("stage_failed", stage_id=meta.fn_name, payload={
                    "error": last_error,
                    "duration_s": duration,
                })
                pipeline_failed = True
                break

        total = round(time.monotonic() - pipeline_start, 3)
        run = await db.get(Run, run_id)
        if run is None:
            return

        if pipeline_failed:
            run.status = "failed"
            run.completed_at = _now()
            await db.commit()
            await emit("pipeline_failed", payload={"error": "One or more stages failed", "duration_s": total})
        else:
            run.status = "completed"
            run.completed_at = _now()
            await db.commit()
            await emit("pipeline_completed", payload={
                "duration_s": total,
                "final_output": _preview(current_value),
            })

        await event_queue.put(None)  # signal SSE stream to close


def _preview(value: Any) -> str:
    """Compact string representation of a stage output for the UI."""
    if value is None:
        return "null"
    s = str(value)
    return s[:200] + "…" if len(s) > 200 else s
