"""Unit tests for plugin discovery."""
from __future__ import annotations

import sys
import textwrap
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

from turtle_server.discovery import load_plugins


@pytest.fixture
def plugin_dir(tmp_path: Path) -> Path:
    return tmp_path


def write_plugin(dir_: Path, name: str, content: str) -> Path:
    p = dir_ / f"{name}.py"
    p.write_text(textwrap.dedent(content))
    return p


def test_load_plugins_finds_stages(plugin_dir: Path):
    write_plugin(
        plugin_dir,
        "simple",
        """
        import sys, os
        sys.path.insert(0, str(__file__.replace('simple.py', '').rstrip('/').replace(
            str(__file__).split('/')[-2], '') + 'packages/server/src'))
        """,
    )
    # Use a simpler approach: write a plugin that directly creates StageMeta
    (plugin_dir / "simple.py").write_text(
        textwrap.dedent(
            """\
            import sys
            from pathlib import Path
            _src = Path(__file__).parent.parent.parent / "src"
            if str(_src) not in sys.path:
                sys.path.insert(0, str(_src))
            from turtle_server.decorators import gpu

            @gpu("cpu")
            def my_test_stage(x: int) -> str:
                return str(x)
            """
        )
    )

    stages = load_plugins(plugin_dir)
    names = [s.fn_name for s in stages]
    assert "my_test_stage" in names


def test_deduplication(plugin_dir: Path, tmp_path: Path):
    stage_def = textwrap.dedent(
        """\
        import sys
        from pathlib import Path
        _src = Path(__file__).parent.parent.parent / "src"
        if str(_src) not in sys.path:
            sys.path.insert(0, str(_src))
        from turtle_server.decorators import gpu

        @gpu("cpu")
        def shared_stage(x: int) -> str:
            return str(x)
        """
    )
    (plugin_dir / "plugin_a.py").write_text(stage_def)
    (plugin_dir / "plugin_b.py").write_text(stage_def)

    stages = load_plugins(plugin_dir)
    names = [s.fn_name for s in stages]
    # shared_stage should appear exactly once
    assert names.count("shared_stage") == 1
