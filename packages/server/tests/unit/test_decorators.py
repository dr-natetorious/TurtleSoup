"""Unit tests for the decorator system and DAG builder."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

from turtle_server.decorators import (
    Context,
    MergeNode,
    StageMeta,
    _StageRef,
    agent,
    cpu,
    gpu,
    mcp,
    pipeline,
)


# ---------------------------------------------------------------------------
# Existing decorator tests (updated: _Chain → Context)
# ---------------------------------------------------------------------------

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


def test_cpu_decorator_returns_stageref_and_is_callable():
    @cpu(retry=2, timeout_s=30)
    def my_stage(x: str) -> str:
        return x.upper()

    assert isinstance(my_stage, _StageRef)
    assert my_stage._stage_meta.retry == 2
    assert my_stage._stage_meta.timeout_s == 30
    assert my_stage._stage_meta.compute == "cpu"
    assert my_stage("hello") == "HELLO"


# ---------------------------------------------------------------------------
# Context DAG builder tests
# ---------------------------------------------------------------------------

def _make_stage(name: str) -> _StageRef:
    meta = StageMeta(
        compute="cpu", compute_target="cpu", retry=1, timeout_s=10,
        input_type="str", output_type="str", fn_name=name,
    )
    ref = _StageRef(lambda x: x, meta)
    ref._stage_meta = meta
    return ref


def test_context_starts_empty():
    ctx = Context()
    assert ctx.nodes == []


def test_context_append_returns_new_context():
    ctx = Context()
    stage = _make_stage("a")
    new_ctx = ctx.append(stage)
    assert new_ctx is not ctx
    assert new_ctx.nodes == [stage]
    assert ctx.nodes == []  # original unchanged (immutable)


def test_context_rshift_appends_stage():
    ctx = Context()
    stage_a = _make_stage("a")
    stage_b = _make_stage("b")
    result = ctx >> stage_a >> stage_b
    assert result.nodes == [stage_a, stage_b]


def test_context_rshift_non_stageref_returns_not_implemented():
    ctx = Context()
    assert ctx.__rshift__("not_a_stage") is NotImplemented


def test_context_is_immutable_fan_out():
    """data >> stage_a and data >> stage_b are independent branches."""
    data = Context()
    stage_a = _make_stage("a")
    stage_b = _make_stage("b")
    branch_a = data >> stage_a
    branch_b = data >> stage_b
    assert branch_a.nodes == [stage_a]
    assert branch_b.nodes == [stage_b]
    assert data.nodes == []  # original unchanged


def test_stageref_rshift_stageref_builds_context():
    """stage_a >> stage_b returns a Context, not a _Chain."""
    stage_a = _make_stage("a")
    stage_b = _make_stage("b")
    result = stage_a >> stage_b
    assert isinstance(result, Context)
    assert result.nodes == [stage_a, stage_b]


def test_stageref_rshift_chains_three():
    stage_a = _make_stage("a")
    stage_b = _make_stage("b")
    stage_c = _make_stage("c")
    result = stage_a >> stage_b >> stage_c
    assert isinstance(result, Context)
    assert [n._stage_meta.fn_name for n in result.nodes] == ["a", "b", "c"]


def test_pipeline_is_decorator():
    @pipeline
    def my_flow(data):
        return data >> _make_stage("x")

    assert my_flow._is_pipeline is True


def test_pipeline_merge_creates_merge_node():
    stage_b = _make_stage("b")
    stage_c = _make_stage("c")
    ctx_b = Context() >> stage_b
    ctx_c = Context() >> stage_c

    merged = pipeline.merge([ctx_b, ctx_c])

    assert isinstance(merged, Context)
    assert len(merged.nodes) == 1
    node = merged.nodes[0]
    assert isinstance(node, MergeNode)
    assert node.branches == [ctx_b, ctx_c]


def test_pipeline_merge_then_chain():
    """pipeline.merge([...]) >> stage_d builds correct DAG."""
    stage_b = _make_stage("b")
    stage_c = _make_stage("c")
    stage_d = _make_stage("d")
    ctx_b = Context() >> stage_b
    ctx_c = Context() >> stage_c

    result = pipeline.merge([ctx_b, ctx_c]) >> stage_d

    assert len(result.nodes) == 2
    assert isinstance(result.nodes[0], MergeNode)
    assert result.nodes[1] is stage_d


def test_full_dag_construction():
    """
    data = Context()
    upper = data >> to_upper        → Context([to_upper])
    lower = data >> to_lower        → Context([to_lower])
    pipeline.merge([upper, lower]) >> join  → Context([MergeNode([...]), join])
    """
    to_upper = _make_stage("to_upper")
    to_lower = _make_stage("to_lower")
    join = _make_stage("join")

    data = Context()
    upper = data >> to_upper
    lower = data >> to_lower
    dag = pipeline.merge([upper, lower]) >> join

    assert len(dag.nodes) == 2
    merge_node = dag.nodes[0]
    assert isinstance(merge_node, MergeNode)
    assert len(merge_node.branches) == 2
    assert merge_node.branches[0].nodes == [to_upper]
    assert merge_node.branches[1].nodes == [to_lower]
    assert dag.nodes[1] is join
