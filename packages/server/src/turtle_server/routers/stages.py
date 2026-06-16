"""
Stages API: lists registered stages from the plugin registry.
"""
from __future__ import annotations

from fastapi import APIRouter

from ..discovery import registry
from ..schemas import StageSchema

router = APIRouter(prefix="/api/stages", tags=["stages"])


@router.get("", response_model=list[StageSchema])
async def list_stages() -> list[StageSchema]:
    """Return all registered stages from the plugin registry."""
    return [
        StageSchema(
            id=meta.fn_name,
            fn_name=meta.fn_name,
            compute=meta.compute,
            compute_target=meta.compute_target,
            retry=meta.retry,
            timeout_s=meta.timeout_s,
            input_type=meta.input_type,
            output_type=meta.output_type,
        )
        for meta in sorted(registry.values(), key=lambda m: m.fn_name)
    ]
