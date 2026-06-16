"""
Pipeline executor: runs stages in order, emits events, updates DB.
"""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone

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
        pipeline_id: str,
        run_id: str,
        stages: list[StageMeta],
        event_queue: asyncio.Queue,  # type: ignore[type-arg]
        db: AsyncSession,
    ) -> None:
        """Execute stages in order, emit events to queue, update DB."""
        seq = 0

        async def emit(
            event_type: str,
            stage_id: str | None = None,
            payload: dict | None = None,
        ) -> None:
            nonlocal seq
            if payload is None:
                payload = {}
            event = {
                "type": event_type,
                "stage_id": stage_id,
                "ts": _ts(),
                **payload,
            }
            await event_queue.put(event)

            # Persist to DB
            run_event = RunEvent(
                run_id=run_id,
                seq=seq,
                event_type=event_type,
                stage_id=stage_id,
                payload=json.dumps(payload),
                ts=_now(),
            )
            db.add(run_event)
            await db.commit()
            seq += 1

        # Mark run as running
        run = await db.get(Run, run_id)
        if run is None:
            return
        run.status = "running"
        run.started_at = _now()
        await db.commit()

        await emit("pipeline_started", payload={"pipeline_id": pipeline_id})

        pipeline_failed = False

        for meta in stages:
            stage_id = meta.fn_name
            await emit("stage_started", stage_id=stage_id, payload={
                "compute": meta.compute,
                "compute_target": meta.compute_target,
            })

            success = False
            last_error = ""

            for attempt in range(max(1, meta.retry)):
                try:
                    if meta.compute in ("cpu", "gpu"):
                        # Run real registered function if available; otherwise mock
                        from . import discovery
                        registered = discovery.registry.get(meta.fn_name)
                        if registered is not None and callable(registered):
                            await asyncio.wait_for(
                                asyncio.to_thread(registered),
                                timeout=meta.timeout_s,
                            )
                        else:
                            # Mock: simulate work
                            await asyncio.sleep(0.05)
                    elif meta.compute == "mcp":
                        # Placeholder for real MCP integration
                        await emit("stage_progress", stage_id=stage_id, payload={
                            "message": f"Connecting to MCP server {meta.compute_target}...",
                            "elapsed_s": 0.0,
                        })
                        await asyncio.sleep(0.05)
                    elif meta.compute in ("agent", "llm"):
                        # Placeholder for real agent/LLM integration
                        await emit("stage_progress", stage_id=stage_id, payload={
                            "message": f"Invoking {meta.compute} model {meta.compute_target}...",
                            "elapsed_s": 0.0,
                        })
                        await asyncio.sleep(0.05)
                    elif meta.compute == "approve":
                        # Human gate — mock auto-approve
                        await asyncio.sleep(0.01)
                    else:
                        await asyncio.sleep(0.05)

                    success = True
                    break
                except asyncio.TimeoutError:
                    last_error = f"Stage {stage_id} timed out after {meta.timeout_s}s"
                except Exception as exc:
                    last_error = str(exc)

            if success:
                await emit("stage_completed", stage_id=stage_id, payload={
                    "duration_s": 0.05,
                    "output_type": meta.output_type,
                })
            else:
                await emit("stage_failed", stage_id=stage_id, payload={
                    "error": last_error,
                    "duration_s": 0.0,
                })
                pipeline_failed = True
                break

        run = await db.get(Run, run_id)
        if run is None:
            return

        if pipeline_failed:
            run.status = "failed"
            run.completed_at = _now()
            await db.commit()
            await emit("pipeline_failed", payload={"error": "One or more stages failed"})
        else:
            run.status = "completed"
            run.completed_at = _now()
            await db.commit()
            await emit("pipeline_completed", payload={"duration_s": 0.0})

        # Signal the SSE stream that we're done
        await event_queue.put(None)
