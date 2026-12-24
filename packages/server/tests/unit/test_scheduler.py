"""Unit tests for GPUScheduler slot assignment and eviction logic."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

from turtle_server.scheduler import GPUScheduler, ServiceSpec


def _spec(name: str, vram: int, slots: int = 1) -> ServiceSpec:
    return ServiceSpec(
        name=name,
        vram_mib=vram,
        health_url="",   # skip health check in tests
        up_cmd=[],       # no-op load
        down_cmd=[],     # no-op evict
        slots=slots,
    )


# ---------------------------------------------------------------------------
# Basic slot grant
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_single_service_grant():
    """Acquiring a slot for a single service loads it and grants immediately."""
    sched = GPUScheduler(total_vram_mib=16_000, specs=[_spec("a", 8_000)])
    async with sched.slot("a"):
        assert sched.vram_used_mib == 8_000
        assert sched._in_use.get("a") == 1
    assert sched._in_use.get("a", 0) == 0


@pytest.mark.asyncio
async def test_unmanaged_service_passes_through():
    """Services not in the registry are not tracked and never block."""
    sched = GPUScheduler(total_vram_mib=16_000, specs=[])
    async with sched.slot("unknown"):
        assert sched.vram_used_mib == 0


@pytest.mark.asyncio
async def test_same_service_concurrent_slots():
    """Multiple stages using the same service run concurrently up to slots limit."""
    sched = GPUScheduler(total_vram_mib=16_000, specs=[_spec("a", 8_000, slots=3)])

    async with sched.slot("a"):
        async with sched.slot("a"):
            assert sched._in_use["a"] == 2
        assert sched._in_use["a"] == 1
    assert sched._in_use.get("a", 0) == 0


@pytest.mark.asyncio
async def test_slots_exhausted_queues_waiter():
    """When all slots are in use, a new request waits until one is released."""
    sched = GPUScheduler(total_vram_mib=16_000, specs=[_spec("a", 4_000, slots=1)])
    order: list[str] = []

    async def stage(label: str, hold: float) -> None:
        async with sched.slot("a"):
            order.append(f"{label}:start")
            await asyncio.sleep(hold)
            order.append(f"{label}:end")

    await asyncio.gather(stage("X", 0.05), stage("Y", 0.0))
    # X must finish before Y starts (slots=1)
    assert order.index("X:end") < order.index("Y:start")


# ---------------------------------------------------------------------------
# Parallel loading
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_two_services_fit_run_in_parallel():
    """Two services that fit simultaneously are both loaded and run concurrently."""
    sched = GPUScheduler(
        total_vram_mib=16_000,
        specs=[_spec("a", 8_000), _spec("b", 8_000)],
    )
    concurrent = []

    async def stage(name: str) -> None:
        async with sched.slot(name):
            concurrent.append(name)
            await asyncio.sleep(0.05)
            concurrent.append(f"{name}:done")

    await asyncio.gather(stage("a"), stage("b"))
    # Both should have started before either finishes
    assert concurrent.index("a") < concurrent.index("b:done")
    assert concurrent.index("b") < concurrent.index("a:done")
    # Services stay warm after use — VRAM is still allocated
    assert "a" in sched._states
    assert "b" in sched._states
    assert sched._in_use.get("a", 0) == 0
    assert sched._in_use.get("b", 0) == 0


@pytest.mark.asyncio
async def test_two_services_dont_fit_serialize():
    """When two services can't coexist in VRAM, the second waits for the first."""
    sched = GPUScheduler(
        total_vram_mib=10_000,
        specs=[_spec("a", 8_000), _spec("b", 8_000)],
    )
    order: list[str] = []

    async def stage(name: str) -> None:
        async with sched.slot(name):
            order.append(f"{name}:start")
            await asyncio.sleep(0.05)
            order.append(f"{name}:end")

    await asyncio.gather(stage("a"), stage("b"))
    # The second service must wait for the first to finish (evict) before starting
    starts = [e for e in order if e.endswith(":start")]
    ends   = [e for e in order if e.endswith(":end")]
    # One must end before the other starts
    assert (
        order.index(ends[0]) < order.index(starts[1])
    )


# ---------------------------------------------------------------------------
# Eviction
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_idle_service_evicted_to_make_room():
    """An idle loaded service is evicted when a new one needs VRAM."""
    sched = GPUScheduler(
        total_vram_mib=10_000,
        specs=[_spec("a", 8_000), _spec("b", 8_000)],
    )
    async with sched.slot("a"):
        pass  # a is now idle (loaded but in_use=0)

    # a stays loaded until something needs its VRAM
    assert "a" in sched._states

    async with sched.slot("b"):
        # a should have been evicted to make room for b
        assert "a" not in sched._states
        assert "b" in sched._states

    # b stays warm after use; a is gone
    assert "b" in sched._states
    assert "a" not in sched._states
    assert sched.vram_used_mib == 8_000


# ---------------------------------------------------------------------------
# Look-ahead batching
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_lookahead_defers_eviction():
    """
    When service A has >= lookahead pending stages, service B's request is
    deferred rather than evicting A — allowing A to batch its work first.
    """
    sched = GPUScheduler(
        total_vram_mib=10_000,
        specs=[_spec("a", 8_000), _spec("b", 8_000)],
        lookahead=2,
    )
    order: list[str] = []

    async def run_a(label: str) -> None:
        async with sched.slot("a"):
            order.append(label)
            await asyncio.sleep(0.02)

    async def run_b() -> None:
        async with sched.slot("b"):
            order.append("b")

    # Start: one A in progress, two more A's and one B all waiting.
    # Expected: A batch (a0, a1, a2) completes before B starts.
    await asyncio.gather(
        run_a("a0"),
        run_a("a1"),
        run_a("a2"),
        run_b(),
    )

    # All a's must appear before b
    b_idx = order.index("b")
    for label in ("a0", "a1", "a2"):
        assert order.index(label) < b_idx, f"{label} ran after b"


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_acquire_release_balance():
    """in_use always returns to 0 after equal acquires and releases."""
    sched = GPUScheduler(total_vram_mib=16_000, specs=[_spec("a", 4_000, slots=4)])
    for _ in range(4):
        await sched.acquire("a")
    for _ in range(4):
        await sched.release("a")
    assert sched._in_use.get("a", 0) == 0


@pytest.mark.asyncio
async def test_status_snapshot_reflects_state():
    """status_snapshot returns current VRAM accounting."""
    sched = GPUScheduler(total_vram_mib=16_000, specs=[_spec("a", 8_000)])
    async with sched.slot("a"):
        snap = sched.status_snapshot()
        assert snap["used_mib"] == 8_000
        assert snap["total_mib"] == 16_000
        assert snap["services"]["a"]["status"] in ("loading", "ready")
