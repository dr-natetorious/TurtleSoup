"""Integration tests for the /api/stages endpoint."""
from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_list_stages_returns_firetruck_stages(client: AsyncClient):
    resp = await client.get("/api/stages")
    assert resp.status_code == 200
    stages = resp.json()
    assert isinstance(stages, list)
    names = [s["fn_name"] for s in stages]
    assert "blender_export" in names


@pytest.mark.asyncio
async def test_stage_has_required_fields(client: AsyncClient):
    resp = await client.get("/api/stages")
    assert resp.status_code == 200
    stages = resp.json()
    assert len(stages) > 0
    for stage in stages:
        assert "id" in stage
        assert "compute" in stage
        assert "compute_target" in stage
        assert "input_type" in stage
        assert "output_type" in stage
        assert "retry" in stage
        assert "timeout_s" in stage
