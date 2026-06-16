"""
Plugin discovery: walks a directory, imports each .py file, and collects
all _stage_meta attributes into a global registry.
"""
from __future__ import annotations

import importlib.util
import inspect
import sys
from pathlib import Path
from typing import Any, Callable

from .decorators import StageMeta

# Mutated in-place so `from .discovery import registry` references stay live
registry: dict[str, StageMeta] = {}      # fn_name → metadata
callables: dict[str, Callable[..., Any]] = {}  # fn_name → callable


def load_plugins(plugins_dir: Path) -> list[StageMeta]:
    """
    Walk plugins_dir, import each .py file, collect all _stage_meta.
    Returns deduplicated list sorted by fn_name.
    """
    seen_meta: dict[str, StageMeta] = {}
    seen_fn: dict[str, Callable[..., Any]] = {}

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
            if isinstance(meta, StageMeta) and callable(obj):
                if meta.fn_name not in seen_meta:
                    seen_meta[meta.fn_name] = meta
                    seen_fn[meta.fn_name] = obj

    result = sorted(seen_meta.values(), key=lambda m: m.fn_name)
    registry.clear()
    registry.update({m.fn_name: m for m in result})
    callables.clear()
    callables.update(seen_fn)
    return result
