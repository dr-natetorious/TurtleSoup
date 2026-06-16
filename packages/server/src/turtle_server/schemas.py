"""
Pydantic schemas for request/response validation.
"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class StageSchema(BaseModel):
    id: str
    fn_name: str
    compute: str
    compute_target: str
    retry: int
    timeout_s: int
    input_type: str
    output_type: str

    model_config = {"from_attributes": True}


class PipelineCreate(BaseModel):
    name: str
    file_path: str
    graph_json: str = "{}"


class PipelineResponse(BaseModel):
    id: str
    name: str
    file_path: str
    graph_json: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class PipelinePatch(BaseModel):
    graph_json: str | None = None
    name: str | None = None


class RunCreate(BaseModel):
    pipeline_id: str | None = None
    stages: list[str] = []          # ordered stage fn_names (canvas topo sort)
    initial_input: str | None = None  # JSON-encoded first-stage input


class RunResponse(BaseModel):
    id: str
    pipeline_id: str | None
    status: str
    started_at: datetime | None
    completed_at: datetime | None

    model_config = {"from_attributes": True}


class RunEventSchema(BaseModel):
    id: int
    run_id: str
    seq: int
    event_type: str
    stage_id: str | None
    payload: dict
    ts: datetime

    model_config = {"from_attributes": True}


class CstPatchOp(BaseModel):
    op: str  # update_decorator | add_stage | remove_stage | update_chain
    fn_name: str | None = None
    pipeline_fn: str | None = None
    param: str | None = None
    value: object | None = None
    stage_code: str | None = None
    stage_fn: str | None = None
    chain: list[str] | None = None
