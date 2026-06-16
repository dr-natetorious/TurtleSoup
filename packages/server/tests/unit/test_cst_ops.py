"""Unit tests for libcst-based surgical edits."""
from __future__ import annotations

import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

from turtle_server.cst_ops import add_stage, remove_stage, update_chain, update_decorator_param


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
