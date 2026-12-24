"""
Pipelines API: CRUD for pipeline records and CST-based .py file edits.
"""
from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..cst_ops import (
    add_stage,
    dag_to_python,
    remove_stage,
    update_chain,
    update_decorator_param,
)
from ..db import get_db
from ..models import Pipeline
from ..schemas import CstPatchOp, PipelineCreate, PipelinePatch, PipelineResponse

router = APIRouter(prefix="/api/pipelines", tags=["pipelines"])

# Directory for auto-generated pipeline files (overridable via env)
_PIPELINES_DIR = Path(os.environ.get("TURTLE_PIPELINES_DIR", "/tmp/turtle_pipelines"))


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _safe_name(name: str) -> str:
    """Sanitize pipeline name for use as a filename."""
    return "".join(c if c.isalnum() or c == "_" else "_" for c in name)


@router.get("", response_model=list[PipelineResponse])
async def list_pipelines(db: AsyncSession = Depends(get_db)) -> list[Pipeline]:
    result = await db.execute(select(Pipeline).order_by(Pipeline.created_at))
    return list(result.scalars().all())


@router.post("", response_model=PipelineResponse, status_code=201)
async def create_pipeline(
    body: PipelineCreate,
    db: AsyncSession = Depends(get_db),
) -> Pipeline:
    now = _now()

    if body.file_path:
        file_path = body.file_path
    else:
        _PIPELINES_DIR.mkdir(parents=True, exist_ok=True)
        safe = _safe_name(body.name)
        file_path = str(_PIPELINES_DIR / f"{safe}_{str(uuid.uuid4())[:8]}.py")

    # Write initial pipeline.py if it doesn't already exist
    py_path = Path(file_path)
    if not py_path.exists():
        py_path.parent.mkdir(parents=True, exist_ok=True)
        py_path.write_text(
            f"from turtle_server.decorators import pipeline\n\n"
            f"@pipeline\ndef {body.name}():\n    pass\n"
        )

    pipeline = Pipeline(
        id=str(uuid.uuid4()),
        name=body.name,
        file_path=file_path,
        graph_json=body.graph_json,
        created_at=now,
        updated_at=now,
    )
    db.add(pipeline)
    await db.commit()
    await db.refresh(pipeline)
    return pipeline


@router.get("/{pipeline_id}", response_model=PipelineResponse)
async def get_pipeline(
    pipeline_id: str,
    db: AsyncSession = Depends(get_db),
) -> Pipeline:
    pipeline = await db.get(Pipeline, pipeline_id)
    if pipeline is None:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    return pipeline


@router.patch("/{pipeline_id}", response_model=PipelineResponse)
async def patch_pipeline(
    pipeline_id: str,
    body: PipelinePatch,
    db: AsyncSession = Depends(get_db),
) -> Pipeline:
    pipeline = await db.get(Pipeline, pipeline_id)
    if pipeline is None:
        raise HTTPException(status_code=404, detail="Pipeline not found")

    if body.name is not None:
        pipeline.name = body.name
    if body.graph_json is not None:
        try:
            data = json.loads(body.graph_json)
        except json.JSONDecodeError:
            # Not JSON — store as-is
            pipeline.graph_json = body.graph_json
            pipeline.updated_at = _now()
            await db.commit()
            await db.refresh(pipeline)
            return pipeline

        if isinstance(data, dict) and "op" in data:
            # CST patch op
            op = CstPatchOp(**data)
            py_path = Path(pipeline.file_path)
            if not py_path.exists():
                raise HTTPException(status_code=400, detail=f"File not found: {pipeline.file_path}")
            source = py_path.read_text()
            if op.op == "update_decorator" and op.fn_name and op.param is not None:
                source = update_decorator_param(source, op.fn_name, op.param, op.value)
            elif op.op == "add_stage" and op.pipeline_fn and op.stage_code:
                source = add_stage(source, op.pipeline_fn, op.stage_code)
            elif op.op == "remove_stage" and op.pipeline_fn and op.stage_fn:
                source = remove_stage(source, op.pipeline_fn, op.stage_fn)
            elif op.op == "update_chain" and op.pipeline_fn and op.chain is not None:
                source = update_chain(source, op.pipeline_fn, op.chain)
            else:
                raise HTTPException(status_code=400, detail=f"Unknown op: {op.op}")
            py_path.write_text(source)

        elif isinstance(data, dict) and "nodes" in data and "edges" in data:
            # Canvas DAG update: regenerate pipeline.py from graph
            source = dag_to_python(data, pipeline.name)
            py_path = Path(pipeline.file_path)
            py_path.parent.mkdir(parents=True, exist_ok=True)
            py_path.write_text(source)
            pipeline.graph_json = body.graph_json

        else:
            # Plain graph_json storage (no file update)
            pipeline.graph_json = body.graph_json

    pipeline.updated_at = _now()
    await db.commit()
    await db.refresh(pipeline)
    return pipeline


@router.delete("/{pipeline_id}", status_code=204, response_class=Response)
async def delete_pipeline(
    pipeline_id: str,
    db: AsyncSession = Depends(get_db),
) -> Response:
    pipeline = await db.get(Pipeline, pipeline_id)
    if pipeline is None:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    await db.delete(pipeline)
    await db.commit()
    return Response(status_code=204)
