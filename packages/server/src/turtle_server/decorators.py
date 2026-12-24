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
    return repr(annotation)


@dataclass
class MergeNode:
    """Fan-in: collect outputs from parallel branch contexts into a list."""
    branches: list  # list[Context]


class Context:
    """Immutable DAG builder. >> appends stages; pipeline.merge() for fan-in."""

    def __init__(self, nodes: list | None = None) -> None:
        self._nodes: list = list(nodes or [])

    def append(self, stage: _StageRef) -> Context:
        """Official API: add a stage to this context. Returns new Context."""
        return Context(self._nodes + [stage])

    def __rshift__(self, other: _StageRef) -> Context:
        """Syntactic sugar for append(). Delegates to the official API."""
        if isinstance(other, _StageRef):
            return self.append(other)
        return NotImplemented

    @property
    def nodes(self) -> list:
        return list(self._nodes)

    def __repr__(self) -> str:
        return f"Context({self._nodes!r})"


class _StageRef:
    """Wraps a decorated stage function and supports >> chaining."""

    def __init__(self, fn: Callable, meta: StageMeta) -> None:
        self._fn = fn
        self._stage_meta = meta
        functools.update_wrapper(self, fn)

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        return self._fn(*args, **kwargs)

    def __rshift__(self, other: _StageRef) -> Context:
        """stage_a >> stage_b → Context([stage_a, stage_b])."""
        if isinstance(other, _StageRef):
            return Context([self, other])
        return NotImplemented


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
        ref._stage_meta = meta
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


class _Pipeline:
    """@pipeline decorator and DAG utility methods. Import as `pipeline`."""

    def __call__(self, fn: Callable) -> Callable:
        """Mark a function as a pipeline entry point."""
        fn._is_pipeline = True  # type: ignore[attr-defined]
        return fn

    def merge(self, branches: list) -> Context:
        """Fan-in: collect outputs of parallel branches as a list, then continue."""
        return Context([MergeNode(list(branches))])

    def stage(self, fn: "_StageRef", *, retry: int | None = None, timeout_s: int | None = None) -> "_StageRef":
        """Return fn with overridden retry/timeout metadata (per-node inspector params)."""
        import copy as _copy
        meta = _copy.copy(fn._stage_meta)
        if retry is not None:
            meta.retry = retry
        if timeout_s is not None:
            meta.timeout_s = timeout_s
        return _StageRef(fn._fn, meta)


pipeline = _Pipeline()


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
