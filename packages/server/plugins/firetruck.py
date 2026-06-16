"""
Firetruck asset pipeline: Blender export -> UE5 import -> material assignment
-> CPP generation -> compilation.
"""
from __future__ import annotations

import sys
from pathlib import Path

# Make the src package importable when run as a plugin
_src = Path(__file__).parent.parent / "src"
if str(_src) not in sys.path:
    sys.path.insert(0, str(_src))

from turtle_server.decorators import agent, gpu, mcp, pipeline

# Simple type aliases used as annotation markers
FBX = Path
UAsset = str
CPP = Path


@gpu("cpu", retry=1, timeout_s=60)
def blender_export(blend_file: Path) -> FBX:
    """Export a Blender scene to FBX format."""
    import subprocess

    result = subprocess.run(
        [
            "blender",
            "--background",
            str(blend_file),
            "--python",
            "export_fbx.py",
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Blender export failed: {result.stderr}")
    return Path(str(blend_file).replace(".blend", ".fbx"))


@mcp("mcp-unreal", retry=2, timeout_s=120)
def ue_import(fbx: FBX) -> UAsset:
    """Import an FBX file into Unreal Engine via MCP server."""
    # MCP call handled by executor — stub body only
    pass  # type: ignore[return-value]


@mcp("mcp-unreal", retry=1, timeout_s=30)
def assign_materials(asset: UAsset) -> UAsset:
    """Assign materials to an imported UE asset via MCP."""
    pass  # type: ignore[return-value]


@agent("claude", retry=2, timeout_s=300)
def gen_cpp(asset: UAsset) -> CPP:
    """Generate C++ component code for a UAsset via Claude agent."""
    pass  # type: ignore[return-value]


@mcp("mcp-unreal", retry=1, timeout_s=300)
def compile_ue(cpp: CPP) -> UAsset:
    """Compile generated C++ and hot-reload into Unreal Engine."""
    pass  # type: ignore[return-value]


@pipeline
def firetruck_asset(blend_file: Path):
    """Full pipeline: Blender -> FBX -> UE5 -> Materials -> C++ -> Compile."""
    return blend_file >> blender_export >> ue_import >> assign_materials >> gen_cpp >> compile_ue
