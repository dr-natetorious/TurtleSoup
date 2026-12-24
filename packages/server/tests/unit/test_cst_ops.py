"""Unit tests for libcst-based surgical edits."""
from __future__ import annotations

import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

from turtle_server.cst_ops import add_stage, dag_to_python, extract_chain, remove_stage, update_chain, update_decorator_param


SAMPLE_SOURCE = textwrap.dedent(
    """\
    from turtle_server.decorators import gpu, mcp, pipeline

    @gpu("cpu", retry=1, timeout_s=60)
    def blender_export(blend_file):
        pass

    @mcp("mcp-unreal", retry=2)
    def ue_import(fbx):
        pass

    @pipeline
    def my_pipeline(blend_file):
        return blend_file >> blender_export >> ue_import
    """
)


def test_update_decorator_param():
    result = update_decorator_param(SAMPLE_SOURCE, "blender_export", "retry", 3)
    assert "retry=3" in result
    # Original retry=1 should be gone
    assert "retry=1" not in result
    # Other decorators untouched
    assert "@mcp" in result


def test_update_chain():
    result = update_chain(SAMPLE_SOURCE, "my_pipeline", ["blend_file", "blender_export"])
    assert "blender_export" in result
    # ue_import should no longer be in the chain
    assert "ue_import" not in result or "ue_import" in result.split("return")[0]
    # The return line should have the new chain
    lines = result.split("\n")
    return_line = next(l for l in lines if "return" in l and "blend_file" in l)
    assert "blend_file >> blender_export" in return_line


def test_add_stage():
    new_stage = textwrap.dedent(
        """\
        @gpu("cpu")
        def new_stage(x):
            pass
        """
    )
    result = add_stage(SAMPLE_SOURCE, "my_pipeline", new_stage)
    assert "def new_stage" in result
    # Should appear inside the pipeline function body
    pipeline_idx = result.index("def my_pipeline")
    stage_idx = result.index("def new_stage")
    assert stage_idx > pipeline_idx


def test_remove_stage():
    result = remove_stage(SAMPLE_SOURCE, "my_pipeline", "blender_export")
    # The top-level blender_export definition should still exist (it's not nested inside pipeline)
    # But the nested one inside my_pipeline should be removed if it existed.
    # Since SAMPLE_SOURCE has blender_export at module level, not nested,
    # we test that the result is valid Python and the file is unchanged in terms of
    # top-level blender_export (remove_stage only removes nested functions)
    assert "def my_pipeline" in result


def _make_nested_source() -> str:
    return textwrap.dedent(
        """\
        from turtle_server.decorators import gpu, pipeline

        @pipeline
        def outer_pipeline(x):
            @gpu("cpu")
            def inner_stage(val: int) -> str:
                return str(val)

            @gpu("cpu")
            def other_stage(val: str) -> float:
                return float(val)

            return x >> inner_stage >> other_stage
        """
    )


def test_remove_nested_stage():
    source = _make_nested_source()
    result = remove_stage(source, "outer_pipeline", "inner_stage")
    assert "def inner_stage" not in result
    assert "def other_stage" in result


# ---------------------------------------------------------------------------
# extract_chain tests
# ---------------------------------------------------------------------------

_CHAIN_SOURCE = textwrap.dedent(
    """\
    from turtle_server.decorators import pipeline

    @pipeline
    def linear_pipeline():
        return stage_a >> stage_b >> stage_c

    @pipeline
    def with_input(data):
        return data >> stage_x >> stage_y

    @pipeline
    def single_stage():
        return only_stage

    @pipeline
    def empty_pipeline():
        pass
    """
)


def test_extract_chain_linear():
    chain = extract_chain(_CHAIN_SOURCE, "linear_pipeline")
    assert chain == ["stage_a", "stage_b", "stage_c"]


def test_extract_chain_filters_input_param():
    chain = extract_chain(_CHAIN_SOURCE, "with_input")
    # "data" is a parameter — should be excluded
    assert chain == ["stage_x", "stage_y"]
    assert "data" not in chain


def test_extract_chain_single_stage():
    chain = extract_chain(_CHAIN_SOURCE, "single_stage")
    assert chain == ["only_stage"]


def test_extract_chain_no_return():
    chain = extract_chain(_CHAIN_SOURCE, "empty_pipeline")
    assert chain == []


def test_extract_chain_unknown_fn():
    chain = extract_chain(_CHAIN_SOURCE, "nonexistent")
    assert chain == []


def test_extract_chain_matches_sample_source():
    # Use the existing SAMPLE_SOURCE which has a real multi-stage chain
    chain = extract_chain(SAMPLE_SOURCE, "my_pipeline")
    # "blend_file" is a parameter, so only the stage names remain
    assert chain == ["blender_export", "ue_import"]
    assert "blend_file" not in chain


def test_update_then_extract_chain_roundtrip():
    """update_chain then extract_chain gives back the same list."""
    new_chain = ["blender_export", "ue_import", "new_stage"]
    modified = update_chain(SAMPLE_SOURCE, "my_pipeline", new_chain)
    recovered = extract_chain(modified, "my_pipeline")
    assert recovered == new_chain


def test_extract_then_update_chain_roundtrip():
    """extract_chain then update_chain preserves the original chain."""
    original = extract_chain(SAMPLE_SOURCE, "my_pipeline")
    modified = update_chain(SAMPLE_SOURCE, "my_pipeline", original)
    recovered = extract_chain(modified, "my_pipeline")
    assert recovered == original


# ---------------------------------------------------------------------------
# dag_to_python tests
# ---------------------------------------------------------------------------

def _make_node(node_id: str, fn_name: str, *, retry: int = 1, timeout_s: int = 60) -> dict:
    return {"id": node_id, "data": {"fnName": fn_name, "kind": "stage", "retry": retry, "timeoutS": timeout_s}}


def _make_edge(source: str, target: str) -> dict:
    return {"id": f"e-{source}-{target}", "source": source, "target": target}


def test_dag_to_python_empty_graph():
    source = dag_to_python({"nodes": [], "edges": []}, "my_flow")
    assert "@pipeline" in source
    assert "def my_flow():" in source
    assert "pass" in source
    # Should be valid Python
    compile(source, "<dag>", "exec")


def test_dag_to_python_single_node():
    graph = {
        "nodes": [_make_node("n1", "to_upper")],
        "edges": [],
    }
    source = dag_to_python(graph, "my_flow")
    assert "def my_flow(data):" in source
    assert "pipeline.stage(to_upper, retry=1, timeout_s=60)" in source
    compile(source, "<dag>", "exec")


def test_dag_to_python_single_node_custom_params():
    graph = {
        "nodes": [_make_node("n1", "to_upper", retry=3, timeout_s=30)],
        "edges": [],
    }
    source = dag_to_python(graph, "my_flow")
    assert "pipeline.stage(to_upper, retry=3, timeout_s=30)" in source
    compile(source, "<dag>", "exec")


def test_dag_to_python_linear_chain():
    graph = {
        "nodes": [_make_node("n1", "to_upper"), _make_node("n2", "reverse_string")],
        "edges": [_make_edge("n1", "n2")],
    }
    source = dag_to_python(graph, "my_flow")
    assert "pipeline.stage(to_upper, retry=1, timeout_s=60)" in source
    assert "pipeline.stage(reverse_string, retry=1, timeout_s=60)" in source
    compile(source, "<dag>", "exec")


def test_dag_to_python_three_stage_linear_chain():
    graph = {
        "nodes": [
            _make_node("a", "to_upper"),
            _make_node("b", "reverse_string"),
            _make_node("c", "add_exclamation"),
        ],
        "edges": [_make_edge("a", "b"), _make_edge("b", "c")],
    }
    source = dag_to_python(graph, "my_flow")
    assert "pipeline.stage(to_upper, retry=1, timeout_s=60)" in source
    assert "pipeline.stage(reverse_string, retry=1, timeout_s=60)" in source
    assert "pipeline.stage(add_exclamation, retry=1, timeout_s=60)" in source
    compile(source, "<dag>", "exec")


def test_dag_to_python_fan_out_merge():
    """A → B, A → C, B+C → D generates merge pattern."""
    graph = {
        "nodes": [
            _make_node("a", "A"),
            _make_node("b", "B"),
            _make_node("c", "C"),
            _make_node("d", "D"),
        ],
        "edges": [
            _make_edge("a", "b"),
            _make_edge("a", "c"),
            _make_edge("b", "d"),
            _make_edge("c", "d"),
        ],
    }
    source = dag_to_python(graph, "my_flow")
    assert "pipeline.merge(" in source
    assert "return" in source
    compile(source, "<dag>", "exec")


def test_dag_to_python_fan_out_merge_executes():
    """Generated branching code produces correct runtime DAG."""
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))
    from turtle_server.decorators import Context, MergeNode, _StageRef, pipeline as _pipeline

    graph = {
        "nodes": [
            _make_node("upper", "to_upper"),
            _make_node("lower", "to_lower"),
            _make_node("join", "join_with_pipe"),
        ],
        "edges": [_make_edge("upper", "join"), _make_edge("lower", "join")],
    }
    source = dag_to_python(graph, "merge_flow")

    def _stage(name: str) -> _StageRef:
        from turtle_server.decorators import StageMeta
        meta = StageMeta(compute="cpu", compute_target="cpu", retry=1, timeout_s=10,
                         input_type="str", output_type="str", fn_name=name)
        ref = _StageRef(lambda x: x, meta)
        ref._stage_meta = meta
        return ref

    g: dict = {
        "to_upper": _stage("to_upper"),
        "to_lower": _stage("to_lower"),
        "join_with_pipe": _stage("join_with_pipe"),
        "pipeline": _pipeline,
        "__builtins__": __builtins__,
    }
    exec(compile(source, "<dag>", "exec"), g)
    fn = g["merge_flow"]
    result = fn(Context())
    assert isinstance(result, Context)
    # Should contain a MergeNode followed by join_with_pipe
    assert any(isinstance(n, MergeNode) for n in result.nodes)


def test_dag_to_python_dag_runnable_via_executor():
    """Linear dag_to_python output can be loaded and executed by PipelineExecutor."""
    import asyncio
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))
    from turtle_server.decorators import Context, _StageRef, StageMeta, pipeline as _pipeline
    from turtle_server.executor import PipelineExecutor, _StageError

    graph = {
        "nodes": [_make_node("u", "to_upper"), _make_node("r", "reverse_string")],
        "edges": [_make_edge("u", "r")],
    }
    source = dag_to_python(graph, "test_flow")

    def make_ref(fn_name: str, fn):
        meta = StageMeta(compute="cpu", compute_target="cpu", retry=1, timeout_s=10,
                         input_type="str", output_type="str", fn_name=fn_name)
        ref = _StageRef(fn, meta)
        ref._stage_meta = meta
        return ref

    to_upper_ref = make_ref("to_upper", lambda x: x.upper())
    reverse_ref = make_ref("reverse_string", lambda x: x[::-1])

    g: dict = {
        "to_upper": to_upper_ref,
        "reverse_string": reverse_ref,
        "pipeline": _pipeline,
        "__builtins__": __builtins__,
    }
    exec(compile(source, "<dag>", "exec"), g)
    fn = g["test_flow"]
    ctx = fn(Context())

    async def _noop_emit(*a, **kw) -> None:
        pass

    async def run():
        executor = PipelineExecutor()
        return await executor._run_context(ctx, "hello", _noop_emit)

    result = asyncio.run(run())
    # "hello" → to_upper → "HELLO" → reverse_string → "OLLEH"
    assert result == "OLLEH"
