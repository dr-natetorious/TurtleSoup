"""Integration tests for the /api/runs endpoint."""
from __future__ import annotations

import asyncio

import pytest
from httpx import AsyncClient


async def _create_pipeline(client: AsyncClient, name: str = "test_pipeline") -> str:
    resp = await client.post(
        "/api/pipelines",
        json={"name": name, "file_path": "/tmp/test.py", "graph_json": "{}"},
    )
    assert resp.status_code == 201
    return resp.json()["id"]


@pytest.mark.asyncio
async def test_create_run(client: AsyncClient):
    # Ad-hoc run with inline stages (no pipeline_id required)
    resp = await client.post("/api/runs", json={"stages": ["to_upper", "reverse_string"]})
    assert resp.status_code == 201
    data = resp.json()
    assert "id" in data
    assert data["status"] in ("pending", "running")


@pytest.mark.asyncio
async def test_create_run_with_pipeline_id(client: AsyncClient):
    pipeline_id = await _create_pipeline(client)
    resp = await client.post("/api/runs", json={"pipeline_id": pipeline_id, "stages": ["to_upper"]})
    assert resp.status_code == 201
    data = resp.json()
    assert data["pipeline_id"] == pipeline_id


@pytest.mark.asyncio
async def test_get_run_status(client: AsyncClient):
    pipeline_id = await _create_pipeline(client, "status_pipeline")
    create_resp = await client.post("/api/runs", json={"pipeline_id": pipeline_id})
    run_id = create_resp.json()["id"]

    resp = await client.get(f"/api/runs/{run_id}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == run_id
    assert data["status"] in ("pending", "running", "completed", "failed")


@pytest.mark.asyncio
async def test_run_events_stream(client: AsyncClient):
    pipeline_id = await _create_pipeline(client, "events_pipeline")
    create_resp = await client.post("/api/runs", json={"pipeline_id": pipeline_id})
    run_id = create_resp.json()["id"]

    # Give executor a moment to start
    await asyncio.sleep(0.1)

    # Consume the SSE stream — collect up to first few events
    events = []
    async with client.stream("GET", f"/api/runs/{run_id}/events") as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers.get("content-type", "")
        async for line in resp.aiter_lines():
            if line.startswith("data:"):
                import json
                event = json.loads(line[5:].strip())
                events.append(event)
                if event.get("event_type") in ("pipeline_started", "pipeline_completed", "pipeline_failed"):
                    break
            if len(events) >= 3:
                break

    assert len(events) > 0
    assert all("event_type" in e for e in events)

    # Also verify run_id is present in events
    assert all(e.get("run_id") == run_id for e in events)
