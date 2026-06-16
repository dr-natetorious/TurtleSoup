"""Integration tests for the /api/pipelines endpoint."""
from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_create_pipeline(client: AsyncClient):
    resp = await client.post(
        "/api/pipelines",
        json={"name": "test_pipeline", "file_path": "/tmp/test.py", "graph_json": "{}"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert "id" in data
    assert data["name"] == "test_pipeline"


@pytest.mark.asyncio
async def test_list_pipelines(client: AsyncClient):
    # Create two pipelines
    await client.post(
        "/api/pipelines",
        json={"name": "pipeline_a", "file_path": "/tmp/a.py", "graph_json": "{}"},
    )
    await client.post(
        "/api/pipelines",
        json={"name": "pipeline_b", "file_path": "/tmp/b.py", "graph_json": "{}"},
    )
    resp = await client.get("/api/pipelines")
    assert resp.status_code == 200
    pipelines = resp.json()
    names = [p["name"] for p in pipelines]
    assert "pipeline_a" in names
    assert "pipeline_b" in names


@pytest.mark.asyncio
async def test_get_pipeline(client: AsyncClient):
    create_resp = await client.post(
        "/api/pipelines",
        json={"name": "my_pipeline", "file_path": "/tmp/my.py", "graph_json": '{"nodes":[]}'},
    )
    pipeline_id = create_resp.json()["id"]

    resp = await client.get(f"/api/pipelines/{pipeline_id}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == pipeline_id
    assert data["name"] == "my_pipeline"
    assert data["graph_json"] == '{"nodes":[]}'


@pytest.mark.asyncio
async def test_patch_graph_json(client: AsyncClient):
    create_resp = await client.post(
        "/api/pipelines",
        json={"name": "patch_target", "file_path": "/tmp/p.py", "graph_json": "{}"},
    )
    pipeline_id = create_resp.json()["id"]

    new_graph = '{"nodes":["a","b"]}'
    resp = await client.patch(
        f"/api/pipelines/{pipeline_id}",
        json={"graph_json": new_graph},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["graph_json"] == new_graph
