"""Integration tests for the /api/runs endpoint."""
from __future__ import annotations

import asyncio
import json
import textwrap
from pathlib import Path

import pytest
from httpx import AsyncClient


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write_pipeline(tmp_path: Path, name: str, chain: list[str]) -> Path:
    """Write a simple linear pipeline file. Stages are bare names (no data param)."""
    chain_expr = " >> ".join(chain)
    source = textwrap.dedent(f"""\
        from turtle_server.decorators import pipeline

        @pipeline
        def {name}():
            return {chain_expr}
    """)
    py_file = tmp_path / f"{name}.py"
    py_file.write_text(source)
    return py_file


def _write_merge_pipeline(
    tmp_path: Path,
    name: str,
    branches: list[list[str]],
    final: str,
) -> Path:
    """Write a fan-out/fan-in pipeline using pipeline.merge()."""
    branch_lines = []
    branch_vars = []
    for i, chain in enumerate(branches):
        var = f"b{i}"
        branch_vars.append(var)
        chain_expr = " >> ".join(chain)
        branch_lines.append(f"    {var} = data >> {chain_expr}")

    merge_args = ", ".join(branch_vars)
    source = textwrap.dedent(f"""\
        from turtle_server.decorators import pipeline

        @pipeline
        def {name}(data):
    """) + "\n".join(branch_lines) + f"\n    return pipeline.merge([{merge_args}]) >> {final}\n"
    py_file = tmp_path / f"{name}.py"
    py_file.write_text(source)
    return py_file


async def _create_pipeline_record(client: AsyncClient, name: str, file_path: str) -> str:
    resp = await client.post(
        "/api/pipelines",
        json={"name": name, "file_path": file_path, "graph_json": "{}"},
    )
    assert resp.status_code == 201
    return resp.json()["id"]


async def _collect_sse(client: AsyncClient, run_id: str, limit: int = 30) -> list[dict]:
    """Consume SSE stream and return all events up to a terminal event or limit."""
    events = []
    async with client.stream("GET", f"/api/runs/{run_id}/events") as resp:
        assert resp.status_code == 200
        async for line in resp.aiter_lines():
            if line.startswith("data:"):
                event = json.loads(line[5:].strip())
                events.append(event)
                if event.get("event_type") in ("pipeline_completed", "pipeline_failed"):
                    break
            if len(events) >= limit:
                break
    return events


# ---------------------------------------------------------------------------
# Basic lifecycle tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_create_run(client: AsyncClient, tmp_path: Path):
    py_file = _write_pipeline(tmp_path, "basic_pipeline", ["to_upper"])
    pid = await _create_pipeline_record(client, "basic_pipeline", str(py_file))
    resp = await client.post("/api/runs", json={"pipeline_id": pid})
    assert resp.status_code == 201
    data = resp.json()
    assert "id" in data
    assert data["status"] in ("pending", "running")


@pytest.mark.asyncio
async def test_create_run_with_pipeline_id(client: AsyncClient, tmp_path: Path):
    py_file = _write_pipeline(tmp_path, "pid_pipeline", ["to_upper"])
    pid = await _create_pipeline_record(client, "pid_pipeline", str(py_file))
    resp = await client.post("/api/runs", json={"pipeline_id": pid})
    assert resp.status_code == 201
    assert resp.json()["pipeline_id"] == pid


@pytest.mark.asyncio
async def test_create_run_requires_pipeline_id(client: AsyncClient):
    resp = await client.post("/api/runs", json={})
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_get_run_status(client: AsyncClient, tmp_path: Path):
    py_file = _write_pipeline(tmp_path, "status_pipeline", ["to_upper"])
    pid = await _create_pipeline_record(client, "status_pipeline", str(py_file))
    create_resp = await client.post("/api/runs", json={"pipeline_id": pid})
    run_id = create_resp.json()["id"]

    resp = await client.get(f"/api/runs/{run_id}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == run_id
    assert data["status"] in ("pending", "running", "completed", "failed")


@pytest.mark.asyncio
async def test_run_events_stream(client: AsyncClient, tmp_path: Path):
    py_file = _write_pipeline(tmp_path, "events_pipeline", ["to_upper"])
    pid = await _create_pipeline_record(client, "events_pipeline", str(py_file))
    create_resp = await client.post("/api/runs", json={"pipeline_id": pid})
    run_id = create_resp.json()["id"]

    await asyncio.sleep(0.1)

    events = []
    async with client.stream("GET", f"/api/runs/{run_id}/events") as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers.get("content-type", "")
        async for line in resp.aiter_lines():
            if line.startswith("data:"):
                event = json.loads(line[5:].strip())
                events.append(event)
                if event.get("event_type") in ("pipeline_started", "pipeline_completed", "pipeline_failed"):
                    break
            if len(events) >= 3:
                break

    assert len(events) > 0
    assert all("event_type" in e for e in events)
    assert all(e.get("run_id") == run_id for e in events)


# ---------------------------------------------------------------------------
# Pipeline-file-as-source-of-truth
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_run_reads_chain_from_pipeline_file(client: AsyncClient, tmp_path: Path):
    """POST /api/runs with pipeline_id — stage order comes from pipeline.py."""
    py_file = _write_pipeline(tmp_path, "file_chain_pipeline", ["to_upper", "reverse_string"])
    pipeline_id = await _create_pipeline_record(client, "file_chain_pipeline", str(py_file))

    run_resp = await client.post("/api/runs", json={
        "pipeline_id": pipeline_id,
        "initial_input": '"hello"',
    })
    assert run_resp.status_code == 201
    run_id = run_resp.json()["id"]

    events = await _collect_sse(client, run_id)
    assert any(e.get("event_type") == "pipeline_completed" for e in events), events

    stage_ids = [e["stage_id"] for e in events if e.get("event_type") == "stage_started"]
    assert stage_ids == ["to_upper", "reverse_string"]


@pytest.mark.asyncio
async def test_run_chain_order_not_alphabetical(client: AsyncClient, tmp_path: Path):
    """Chain from file determines order, not alphabetical registry order."""
    py_file = _write_pipeline(tmp_path, "rev_first_pipeline", ["reverse_string", "to_upper"])
    pipeline_id = await _create_pipeline_record(client, "rev_first_pipeline", str(py_file))

    run_resp = await client.post("/api/runs", json={
        "pipeline_id": pipeline_id,
        "initial_input": '"hello"',
    })
    run_id = run_resp.json()["id"]

    events = await _collect_sse(client, run_id)
    assert any(e.get("event_type") == "pipeline_completed" for e in events), events

    stage_ids = [e["stage_id"] for e in events if e.get("event_type") == "stage_started"]
    assert stage_ids == ["reverse_string", "to_upper"]


@pytest.mark.asyncio
async def test_run_output_chains_between_stages(client: AsyncClient, tmp_path: Path):
    """Output of each stage feeds as input to the next; final_output is correct."""
    py_file = _write_pipeline(tmp_path, "chained_output_pipeline", ["to_upper", "add_exclamation"])
    pipeline_id = await _create_pipeline_record(client, "chained_output_pipeline", str(py_file))

    run_resp = await client.post("/api/runs", json={
        "pipeline_id": pipeline_id,
        "initial_input": '"hello"',
    })
    run_id = run_resp.json()["id"]

    events = await _collect_sse(client, run_id)
    completed = next((e for e in events if e.get("event_type") == "pipeline_completed"), None)
    assert completed is not None, events
    assert completed.get("final_output") == "HELLO!"


@pytest.mark.asyncio
async def test_run_after_chain_modification(client: AsyncClient, tmp_path: Path):
    """Modifying the pipeline.py chain via CST then running uses the new order."""
    py_file = _write_pipeline(tmp_path, "mutable_pipeline", ["to_upper", "add_exclamation"])
    pipeline_id = await _create_pipeline_record(client, "mutable_pipeline", str(py_file))

    patch_resp = await client.patch(
        f"/api/pipelines/{pipeline_id}",
        json={"graph_json": json.dumps({
            "op": "update_chain",
            "pipeline_fn": "mutable_pipeline",
            "chain": ["add_exclamation", "to_upper"],
        })},
    )
    assert patch_resp.status_code == 200

    run_resp = await client.post("/api/runs", json={
        "pipeline_id": pipeline_id,
        "initial_input": '"hello"',
    })
    run_id = run_resp.json()["id"]

    events = await _collect_sse(client, run_id)
    assert any(e.get("event_type") == "pipeline_completed" for e in events), events

    stage_ids = [e["stage_id"] for e in events if e.get("event_type") == "stage_started"]
    assert stage_ids == ["add_exclamation", "to_upper"]


# ---------------------------------------------------------------------------
# Fan-out / fan-in (branch + merge)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_run_branch_merge(client: AsyncClient, tmp_path: Path):
    """Fan-out to upper/lower branches, fan-in via join_with_pipe."""
    py_file = _write_merge_pipeline(
        tmp_path,
        "merge_pipeline",
        branches=[["to_upper"], ["to_lower"]],
        final="join_with_pipe",
    )
    pipeline_id = await _create_pipeline_record(client, "merge_pipeline", str(py_file))

    run_resp = await client.post("/api/runs", json={
        "pipeline_id": pipeline_id,
        "initial_input": '"hello"',
    })
    assert run_resp.status_code == 201
    run_id = run_resp.json()["id"]

    events = await _collect_sse(client, run_id)
    completed = next((e for e in events if e.get("event_type") == "pipeline_completed"), None)
    assert completed is not None, events
    # Branch order matches pipeline.merge([upper_branch, lower_branch])
    assert completed.get("final_output") == "HELLO | hello"


@pytest.mark.asyncio
async def test_run_branch_merge_multistage(client: AsyncClient, tmp_path: Path):
    """Each branch has multiple stages; fan-in still produces correct result."""
    # Branch 0: to_upper → add_exclamation  → "HELLO!"
    # Branch 1: reverse_string              → "olleh"
    # join_with_pipe(["HELLO!", "olleh"]) → "HELLO! | olleh"
    py_file = _write_merge_pipeline(
        tmp_path,
        "multi_merge_pipeline",
        branches=[["to_upper", "add_exclamation"], ["reverse_string"]],
        final="join_with_pipe",
    )
    pipeline_id = await _create_pipeline_record(client, "multi_merge_pipeline", str(py_file))

    run_resp = await client.post("/api/runs", json={
        "pipeline_id": pipeline_id,
        "initial_input": '"hello"',
    })
    run_id = run_resp.json()["id"]

    events = await _collect_sse(client, run_id)
    completed = next((e for e in events if e.get("event_type") == "pipeline_completed"), None)
    assert completed is not None, events
    assert completed.get("final_output") == "HELLO! | olleh"


@pytest.mark.asyncio
async def test_run_branch_stage_ids_present(client: AsyncClient, tmp_path: Path):
    """stage_started events are emitted for stages in both branches."""
    py_file = _write_merge_pipeline(
        tmp_path,
        "event_merge_pipeline",
        branches=[["to_upper"], ["reverse_string"]],
        final="join_with_pipe",
    )
    pipeline_id = await _create_pipeline_record(client, "event_merge_pipeline", str(py_file))

    run_resp = await client.post("/api/runs", json={
        "pipeline_id": pipeline_id,
        "initial_input": '"hello"',
    })
    run_id = run_resp.json()["id"]

    events = await _collect_sse(client, run_id)
    stage_ids = {e["stage_id"] for e in events if e.get("event_type") == "stage_started"}
    assert stage_ids == {"to_upper", "reverse_string", "join_with_pipe"}
