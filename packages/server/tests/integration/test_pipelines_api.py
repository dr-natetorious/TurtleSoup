"""Integration tests for the /api/pipelines endpoint."""
from __future__ import annotations

import json
from pathlib import Path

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


# ---------------------------------------------------------------------------
# Auto file creation tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_create_pipeline_auto_creates_file(client: AsyncClient, tmp_path: Path):
    """POST without file_path should auto-create a .py file on disk."""
    import turtle_server.routers.pipelines as p_mod
    orig_dir = p_mod._PIPELINES_DIR
    p_mod._PIPELINES_DIR = tmp_path / "pipelines"
    try:
        resp = await client.post("/api/pipelines", json={"name": "auto_pipe"})
        assert resp.status_code == 201
        data = resp.json()
        assert data["file_path"] != ""
        py_file = Path(data["file_path"])
        assert py_file.exists(), f"Expected .py at {py_file}"
        content = py_file.read_text()
        assert "@pipeline" in content
        assert "def auto_pipe" in content
    finally:
        p_mod._PIPELINES_DIR = orig_dir


@pytest.mark.asyncio
async def test_patch_dag_updates_pipeline_file(client: AsyncClient, tmp_path: Path):
    """PATCH with nodes+edges graph_json regenerates the .py file."""
    py_file = tmp_path / "dag_pipe.py"
    py_file.write_text("# placeholder\n")

    create_resp = await client.post(
        "/api/pipelines",
        json={"name": "dag_pipe", "file_path": str(py_file)},
    )
    assert create_resp.status_code == 201
    pid = create_resp.json()["id"]

    graph = {
        "nodes": [
            {"id": "n1", "data": {"fnName": "to_upper", "kind": "stage"}},
            {"id": "n2", "data": {"fnName": "reverse_string", "kind": "stage"}},
        ],
        "edges": [{"id": "e1", "source": "n1", "target": "n2"}],
    }
    resp = await client.patch(f"/api/pipelines/{pid}", json={"graph_json": json.dumps(graph)})
    assert resp.status_code == 200

    content = py_file.read_text()
    assert "to_upper" in content
    assert "reverse_string" in content
    assert "@pipeline" in content


@pytest.mark.asyncio
async def test_patch_dag_stores_graph_json(client: AsyncClient, tmp_path: Path):
    """PATCH with DAG graph updates the stored graph_json on the record."""
    py_file = tmp_path / "gj_pipe.py"
    py_file.write_text("# placeholder\n")

    create_resp = await client.post(
        "/api/pipelines",
        json={"name": "gj_pipe", "file_path": str(py_file)},
    )
    pid = create_resp.json()["id"]

    graph = {
        "nodes": [{"id": "n1", "data": {"fnName": "to_upper", "kind": "stage"}}],
        "edges": [],
    }
    graph_json_str = json.dumps(graph)
    resp = await client.patch(f"/api/pipelines/{pid}", json={"graph_json": graph_json_str})
    assert resp.status_code == 200
    assert resp.json()["graph_json"] == graph_json_str


@pytest.mark.asyncio
async def test_run_uses_dag_updated_pipeline(client: AsyncClient, tmp_path: Path):
    """After PATCH with DAG, POST /api/runs executes the correct stages."""
    py_file = tmp_path / "run_dag.py"
    py_file.write_text("# placeholder\n")

    create_resp = await client.post(
        "/api/pipelines",
        json={"name": "run_dag", "file_path": str(py_file)},
    )
    pid = create_resp.json()["id"]

    graph = {
        "nodes": [
            {"id": "n1", "data": {"fnName": "to_upper", "kind": "stage"}},
            {"id": "n2", "data": {"fnName": "add_exclamation", "kind": "stage"}},
        ],
        "edges": [{"id": "e1", "source": "n1", "target": "n2"}],
    }
    await client.patch(f"/api/pipelines/{pid}", json={"graph_json": json.dumps(graph)})

    run_resp = await client.post("/api/runs", json={"pipeline_id": pid, "initial_input": '"hello"'})
    assert run_resp.status_code == 201
    run_id = run_resp.json()["id"]

    import asyncio
    import json as _json
    events = []
    async with client.stream("GET", f"/api/runs/{run_id}/events") as resp:
        async for line in resp.aiter_lines():
            if line.startswith("data:"):
                e = _json.loads(line[5:].strip())
                events.append(e)
                if e.get("event_type") in ("pipeline_completed", "pipeline_failed"):
                    break

    completed = next((e for e in events if e["event_type"] == "pipeline_completed"), None)
    assert completed is not None, events
    assert completed["final_output"] == "HELLO!"
