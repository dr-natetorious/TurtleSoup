"""Unit tests for the decorator system."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

from turtle_server.decorators import (
    _Chain,
    _StageRef,
    agent,
    gpu,
    mcp,
)


def test_gpu_attaches_meta():
    @gpu("5060ti")
    def my_stage(x: int) -> str:
        return str(x)

    assert hasattr(my_stage, "_stage_meta")
    meta = my_stage._stage_meta
    assert meta.compute == "gpu"
    assert meta.compute_target == "5060ti"
    assert meta.fn_name == "my_stage"
    assert meta.retry == 1
    assert meta.timeout_s == 60


def test_mcp_attaches_meta():
    @mcp("mcp-unreal")
    def ue_import(fbx: Path) -> str:
        pass

    meta = ue_import._stage_meta
    assert meta.compute == "mcp"
    assert meta.compute_target == "mcp-unreal"
    assert meta.fn_name == "ue_import"


def test_agent_attaches_meta():
    @agent("claude")
    def gen_code(asset: str) -> Path:
        pass

    meta = gen_code._stage_meta
    assert meta.compute == "agent"
    assert meta.compute_target == "claude"
    assert meta.retry == 2
    assert meta.timeout_s == 300


def test_type_extraction():
    @gpu("cpu")
    def typed_stage(blend_file: Path) -> str:
        pass

    meta = typed_stage._stage_meta
    assert meta.input_type == "Path"
    assert meta.output_type == "str"


def test_chain_rshift():
    @gpu("cpu")
    def stage_a(x: int) -> str:
        return str(x)

    @gpu("cpu")
    def stage_b(x: str) -> float:
        return float(x)

    result = stage_a >> stage_b
    assert isinstance(result, _Chain)
    assert len(result.stages) == 2
    assert result.stages[0]._stage_meta.fn_name == "stage_a"
    assert result.stages[1]._stage_meta.fn_name == "stage_b"


def test_chain_accumulates():
    @gpu("cpu")
    def a(x: int) -> str:
        return str(x)

    @gpu("cpu")
    def b(x: str) -> float:
        return float(x)

    @gpu("cpu")
    def c(x: float) -> bool:
        return bool(x)

    chain = a >> b >> c
    assert isinstance(chain, _Chain)
    assert len(chain.stages) == 3
    assert [s._stage_meta.fn_name for s in chain.stages] == ["a", "b", "c"]
