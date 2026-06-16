"""
Plugin discovery: walks a directory, imports each .py file, and collects
all _stage_meta attributes into a global registry.
"""
from __future__ import annotations

import importlib.util
import inspect
import sys
from pathlib import Path

from .decorators import StageMeta

# Module-level registry populated at startup
registry: dict[str, StageMeta] = {}


def load_plugins(plugins_dir: Path) -> list[StageMeta]:
    """
    Walk plugins_dir, import each .py file, collect all _stage_meta.
    Returns deduplicated list sorted by fn_name.
    """
    global registry
    seen: dict[str, StageMeta] = {}

    if not plugins_dir.exists():
        return []

    for py_file in sorted(plugins_dir.glob("*.py")):
        if py_file.name.startswith("_"):
            continue
        module_name = f"turtle_plugins.{py_file.stem}"
        try:
            spec = importlib.util.spec_from_file_location(module_name, py_file)
            if spec is None or spec.loader is None:
                continue
            module = importlib.util.module_from_spec(spec)
            sys.modules[module_name] = module
            spec.loader.exec_module(module)  # type: ignore[attr-defined]
        except Exception as exc:
            print(f"[discovery] Failed to load {py_file}: {exc}")
            continue

        for _name, obj in inspect.getmembers(module):
            meta = getattr(obj, "_stage_meta", None)
            if isinstance(meta, StageMeta):
                if meta.fn_name not in seen:
                    seen[meta.fn_name] = meta

    result = sorted(seen.values(), key=lambda m: m.fn_name)
    # Mutate in-place so that any `from .discovery import registry` references
    # see the updated contents (rebinding would break those references).
    registry.clear()
    registry.update({m.fn_name: m for m in result})
    return result
