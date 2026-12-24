"""
GPU scheduler: manages inference service lifecycle and slot assignment across concurrent runs.

Each GPU service (llama-server, hy3d21, etc.) is an external process started/stopped via
shell commands. The scheduler ensures that:

  1. No-switch wins  — if the needed service is already loaded, grant immediately.
  2. Parallel if fits — load multiple services simultaneously when combined VRAM allows.
  3. Look-ahead batch — before evicting a service that has N+ pending requests, let it
                        finish that batch first (avoids costly back-and-forth switches).
  4. Evict-to-fit     — when VRAM is tight, unload idle services cheapest-first to make room.
  5. Wait             — if nothing can be freed (all services in use), queue the request.

Usage in executor:
    async with scheduler.slot("hy3d21"):
        result = await asyncio.to_thread(stage_fn, current_value)
"""
from __future__ import annotations

import asyncio
import urllib.request
import urllib.error
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ServiceSpec:
    name: str            # matches compute_target in @gpu("name")
    vram_mib: int        # VRAM consumed while this service is loaded
    health_url: str      # GET → 200 means the service is accepting requests
    up_cmd: list[str]    # argv to start the service (runs to completion or in background)
    down_cmd: list[str]  # argv to stop the service
    slots: int = 1       # max concurrent stages (>1 for servers with --parallel N)


@dataclass
class _ServiceState:
    vram_mib: int
    status: str                                     # "loading" | "ready"
    ready_event: asyncio.Event = field(default_factory=asyncio.Event)


class GPUScheduler:
    def __init__(
        self,
        total_vram_mib: int,
        specs: list[ServiceSpec],
        lookahead: int = 3,
    ) -> None:
        self.total_vram_mib = total_vram_mib
        self._specs: dict[str, ServiceSpec] = {s.name: s for s in specs}
        self._lookahead = lookahead
        self._lock = asyncio.Lock()
        self._states: dict[str, _ServiceState] = {}   # loaded or loading services
        self._in_use: dict[str, int] = {}             # active stage count per service
        # Each waiter is (compute_target, Future[ready_event | None]).
        # The future resolves when the slot is granted; its value is the ready_event
        # to await if the service is still loading, else None.
        self._waiters: list[tuple[str, asyncio.Future[asyncio.Event | None]]] = []

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def slot(self, target: str) -> "_SchedulerSlot":
        """Async context manager that acquires and releases a slot for target."""
        return _SchedulerSlot(self, target)

    async def acquire(self, target: str) -> None:
        """Block until the service is loaded and a slot is available."""
        if target not in self._specs:
            return  # unmanaged service — pass through unchanged

        loop = asyncio.get_running_loop()
        async with self._lock:
            status, ready_event, _ = self._try_grant(target)
            if status != "wait":
                future = None
            else:
                future: asyncio.Future[asyncio.Event | None] = loop.create_future()
                self._waiters.append((target, future))

        if future is not None:
            ready_event = await future  # blocks until _dispatch_waiters grants us

        if ready_event is not None:
            await ready_event.wait()

    async def release(self, target: str) -> None:
        """Release a slot and wake any pending waiters."""
        if target not in self._specs:
            return

        async with self._lock:
            count = self._in_use.get(target, 1) - 1
            self._in_use[target] = max(0, count)
            self._dispatch_waiters()

    @property
    def vram_used_mib(self) -> int:
        return sum(s.vram_mib for s in self._states.values())

    def status_snapshot(self) -> dict[str, Any]:
        """For telemetry / vram_update events."""
        return {
            "total_mib": self.total_vram_mib,
            "used_mib": self.vram_used_mib,
            "services": {
                name: {
                    "status": st.status,
                    "vram_mib": st.vram_mib,
                    "in_use": self._in_use.get(name, 0),
                    "pending": self._pending_for(name),
                }
                for name, st in self._states.items()
            },
        }

    # ------------------------------------------------------------------
    # Internal — all methods below must be called under self._lock
    # (except _do_load / _do_evict which release it explicitly)
    # ------------------------------------------------------------------

    def _free_mib(self) -> int:
        return self.total_vram_mib - self.vram_used_mib

    def _pending_for(self, target: str) -> int:
        return sum(1 for t, f in self._waiters if t == target and not f.done())

    def _try_grant(
        self, target: str
    ) -> tuple[str, asyncio.Event | None, bool]:
        """
        Attempt to grant a slot for target.

        Returns (status, ready_event, eviction_triggered):
          ("ready",   None,  False) — granted, service is up
          ("loading", event, bool)  — granted, await event before using service
          ("wait",    None,  False) — cannot grant now
        """
        spec = self._specs[target]
        state = self._states.get(target)

        # ── Case 1: service already loaded/loading ──────────────────────
        if state is not None:
            in_use = self._in_use.get(target, 0)
            if in_use < spec.slots:
                self._in_use[target] = in_use + 1
                if state.status == "ready":
                    return ("ready", None, False)
                return ("loading", state.ready_event, False)
            # Slots exhausted
            return ("wait", None, False)

        # ── Case 2: service not loaded — try to load ────────────────────
        needed = spec.vram_mib

        if self._free_mib() >= needed:
            return self._start_loading(target, spec, evicted=False)

        # Need to evict something
        could_evict, to_evict = self._pick_eviction_set(target, spec)
        if not could_evict:
            return ("wait", None, False)

        for name in to_evict:
            self._evict_now(name)
        return self._start_loading(target, spec, evicted=True)

    def _start_loading(
        self, target: str, spec: ServiceSpec, *, evicted: bool
    ) -> tuple[str, asyncio.Event | None, bool]:
        new_state = _ServiceState(vram_mib=spec.vram_mib, status="loading")
        self._states[target] = new_state
        self._in_use[target] = 1
        asyncio.create_task(self._do_load(target, spec, new_state))
        return ("loading", new_state.ready_event, evicted)

    def _pick_eviction_set(
        self, target: str, spec: ServiceSpec
    ) -> tuple[bool, list[str]]:
        """
        Choose which idle services to evict to free spec.vram_mib for target.

        Look-ahead: if an idle service has >= self._lookahead pending waiters,
        skip evicting it and instead defer our own request (return False).
        This lets that service finish its batch before we switch.
        """
        idle = [
            (name, st)
            for name, st in self._states.items()
            if self._in_use.get(name, 0) == 0
        ]
        if not idle:
            return False, []

        # Sort: prefer evicting services with fewer pending requests (avoid breaking batches)
        idle_sorted = sorted(
            idle,
            key=lambda ns: (
                min(self._pending_for(ns[0]), self._lookahead),
                ns[1].vram_mib,   # smaller footprint second (free minimum needed)
            ),
        )

        to_evict: list[str] = []
        freed = 0
        for name, st in idle_sorted:
            pending = self._pending_for(name)
            if pending >= self._lookahead and freed < spec.vram_mib:
                # This service has a batch of waiters — don't evict it.
                # Return False so our request queues and runs after that batch.
                return False, []
            to_evict.append(name)
            freed += st.vram_mib
            if freed >= spec.vram_mib:
                return True, to_evict

        return False, []

    def _evict_now(self, name: str) -> None:
        """Remove service from VRAM budget immediately; fire-and-forget the down_cmd."""
        self._states.pop(name, None)
        self._in_use.pop(name, None)
        spec = self._specs.get(name)
        if spec and spec.down_cmd:
            asyncio.create_task(self._do_evict(name, spec))

    def _dispatch_waiters(self) -> None:
        """
        Try to grant pending waiters after any state change.
        At most one eviction-triggered load per call (avoids over-evicting).
        """
        eviction_done = False
        still_waiting: list[tuple[str, asyncio.Future[asyncio.Event | None]]] = []

        for target, future in self._waiters:
            if future.done():
                continue

            status, ready_event, evicted = self._try_grant(target)

            if status == "wait":
                still_waiting.append((target, future))
                continue

            if evicted:
                if eviction_done:
                    # Already triggered one eviction this cycle — defer this one
                    # Undo the grant (decrement in_use) and keep waiting
                    self._in_use[target] = max(0, self._in_use.get(target, 1) - 1)
                    still_waiting.append((target, future))
                    continue
                eviction_done = True

            future.set_result(ready_event)

        self._waiters[:] = still_waiting

    # ------------------------------------------------------------------
    # Subprocess management — NOT called under lock
    # ------------------------------------------------------------------

    async def _do_load(
        self, target: str, spec: ServiceSpec, state: _ServiceState
    ) -> None:
        try:
            if spec.up_cmd:
                proc = await asyncio.create_subprocess_exec(
                    *spec.up_cmd,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                await proc.wait()

            if spec.health_url:
                await _wait_healthy(spec.health_url)

            async with self._lock:
                state.status = "ready"
                # Wake any waiters for this service that were blocked on "loading"
                self._dispatch_waiters()

            state.ready_event.set()

        except Exception as exc:
            print(f"[scheduler] Failed to load {target}: {exc}")
            async with self._lock:
                self._states.pop(target, None)
                self._in_use.pop(target, None)
                self._dispatch_waiters()
            # Fail all waiters for this service
            async with self._lock:
                failed = [(t, f) for t, f in self._waiters if t == target]
                self._waiters[:] = [(t, f) for t, f in self._waiters if t != target]
            for _, f in failed:
                if not f.done():
                    f.set_exception(RuntimeError(f"Service {target} failed to load: {exc}"))

    async def _do_evict(self, name: str, spec: ServiceSpec) -> None:
        try:
            proc = await asyncio.create_subprocess_exec(
                *spec.down_cmd,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await proc.wait()
        except Exception as exc:
            print(f"[scheduler] Failed to evict {name}: {exc}")


class _SchedulerSlot:
    __slots__ = ("_scheduler", "_target")

    def __init__(self, scheduler: GPUScheduler, target: str) -> None:
        self._scheduler = scheduler
        self._target = target

    async def __aenter__(self) -> "_SchedulerSlot":
        await self._scheduler.acquire(self._target)
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self._scheduler.release(self._target)


# ------------------------------------------------------------------
# Module-level singleton — set by main.py at startup
# ------------------------------------------------------------------

_scheduler: GPUScheduler | None = None


def init_scheduler(total_vram_mib: int, specs: list[ServiceSpec], lookahead: int = 3) -> GPUScheduler:
    global _scheduler
    _scheduler = GPUScheduler(total_vram_mib, specs, lookahead)
    return _scheduler


def get_scheduler() -> GPUScheduler | None:
    return _scheduler


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

async def _wait_healthy(url: str, timeout_s: float = 180.0) -> None:
    """Poll url until HTTP 200 or timeout."""
    deadline = asyncio.get_event_loop().time() + timeout_s
    while asyncio.get_event_loop().time() < deadline:
        try:
            def _check() -> int:
                with urllib.request.urlopen(url, timeout=3) as r:
                    return r.status
            status = await asyncio.to_thread(_check)
            if status == 200:
                return
        except Exception:
            pass
        await asyncio.sleep(3)
    raise TimeoutError(f"Service at {url} never became healthy within {timeout_s}s")
