"""
Decorator system for TurtleSoup pipeline stages.

Decorators attach _stage_meta to functions at import time via pure reflection
— no AST parsing required.
"""
from __future__ import annotations

import functools
from dataclasses import dataclass
from typing import Any, Callable


@dataclass
class StageMeta:
    compute: str
    compute_target: str
    retry: int
    timeout_s: int
    input_type: str
    output_type: str
    fn_name: str


def _type_name(annotation: Any) -> str:
    """Convert a type annotation to a string name safely."""
    if annotation is None:
        return "None"
    if isinstance(annotation, str):
        return annotation
    if hasattr(annotation, "__name__"):
        return annotation.__name__
    # Handle things like typing generics — fall back to repr
    return repr(annotation)


class _StageRef:
    """Wraps a decorated stage function and supports >> chaining."""

    def __init__(self, fn: Callable, meta: StageMeta) -> None:
        self._fn = fn
        self._stage_meta = meta
        functools.update_wrapper(self, fn)

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        return self._fn(*args, **kwargs)

    def __rshift__(self, other: "_StageRef | _Chain") -> "_Chain":
        if isinstance(other, _Chain):
            return _Chain([self] + other.stages)
        if isinstance(other, _StageRef):
            return _Chain([self, other])
        raise TypeError(f"unsupported operand type for >>: {type(other)}")


class _Chain:
    """Accumulates a sequence of _StageRef objects via >>."""

    def __init__(self, stages: list[_StageRef]) -> None:
        self.stages = stages

    def __rshift__(self, other: "_StageRef | _Chain") -> "_Chain":
        if isinstance(other, _StageRef):
            return _Chain(self.stages + [other])
        if isinstance(other, _Chain):
            return _Chain(self.stages + other.stages)
        raise TypeError(f"unsupported operand type for >>: {type(other)}")


def _make_decorator(
    compute: str,
    compute_target: str,
    retry: int,
    timeout_s: int,
) -> Callable:
    """Return a decorator that attaches _stage_meta to the wrapped function."""

    def decorator(fn: Callable) -> _StageRef:
        annotations = getattr(fn, "__annotations__", {})
        params = [k for k in annotations if k != "return"]
        input_type = _type_name(annotations.get(params[0])) if params else "Any"
        output_type = _type_name(annotations.get("return"))

        meta = StageMeta(
            compute=compute,
            compute_target=compute_target,
            retry=retry,
            timeout_s=timeout_s,
            input_type=input_type,
            output_type=output_type,
            fn_name=fn.__name__,
        )
        ref = _StageRef(fn, meta)
        ref._stage_meta = meta  # also set directly for attribute access
        return ref

    return decorator


def gpu(target: str, retry: int = 1, timeout_s: int = 60) -> Callable:
    """Decorator factory for GPU compute stages."""
    return _make_decorator("gpu", target, retry, timeout_s)


def mcp(server: str, retry: int = 1, timeout_s: int = 120) -> Callable:
    """Decorator factory for MCP server stages."""
    return _make_decorator("mcp", server, retry, timeout_s)


def agent(model: str, retry: int = 2, timeout_s: int = 300) -> Callable:
    """Decorator factory for agent stages."""
    return _make_decorator("agent", model, retry, timeout_s)


def llm(provider: str = "litellm", retry: int = 1, timeout_s: int = 60) -> Callable:
    """Decorator factory for LLM stages."""
    return _make_decorator("llm", provider, retry, timeout_s)


def cpu(retry: int = 1, timeout_s: int = 60) -> Callable:
    """Decorator factory for CPU stages."""
    return _make_decorator("cpu", "cpu", retry, timeout_s)


def approve(reviewers: list[str] | None = None, timeout_s: int = 86400) -> Callable:
    """Decorator factory for human approval stages."""
    target = ",".join(reviewers) if reviewers else "any"
    return _make_decorator("approve", target, 0, timeout_s)


def pipeline(fn: Callable) -> Callable:
    """Mark a function as a pipeline entry point."""
    fn._is_pipeline = True  # type: ignore[attr-defined]
    return fn


def pipeline_ref(name: str, version: str = "latest") -> Callable:
    """Reference an external pipeline as a stage."""
    def decorator(fn: Callable) -> _StageRef:
        annotations = getattr(fn, "__annotations__", {})
        params = [k for k in annotations if k != "return"]
        input_type = _type_name(annotations.get(params[0])) if params else "Any"
        output_type = _type_name(annotations.get("return"))
        meta = StageMeta(
            compute="pipeline_ref",
            compute_target=f"{name}@{version}",
            retry=0,
            timeout_s=3600,
            input_type=input_type,
            output_type=output_type,
            fn_name=fn.__name__,
        )
        ref = _StageRef(fn, meta)
        ref._stage_meta = meta
        ref._pipeline_ref_name = name  # type: ignore[attr-defined]
        ref._pipeline_ref_version = version  # type: ignore[attr-defined]
        return ref
    return decorator
