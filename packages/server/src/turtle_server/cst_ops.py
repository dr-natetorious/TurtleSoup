"""
libcst-based surgical edits to pipeline .py files.
Each function only touches what its docstring says it touches.
"""
from __future__ import annotations

from typing import Any, Sequence, Union

import libcst as cst


# ---------------------------------------------------------------------------
# update_decorator_param
# ---------------------------------------------------------------------------

class _UpdateDecoratorParam(cst.CSTTransformer):
    """Change a kwarg value in fn_name's decorator without touching anything else."""

    def __init__(self, fn_name: str, param: str, value: Any) -> None:
        self._fn_name = fn_name
        self._param = param
        self._value = value

    def _make_value(self) -> cst.BaseExpression:
        v = self._value
        if isinstance(v, bool):
            return cst.Name("True") if v else cst.Name("False")
        if isinstance(v, int):
            return cst.Integer(str(v))
        if isinstance(v, float):
            return cst.Float(str(v))
        if v is None:
            return cst.Name("None")
        return cst.SimpleString(repr(str(v)))

    def leave_FunctionDef(
        self, original_node: cst.FunctionDef, updated_node: cst.FunctionDef
    ) -> cst.FunctionDef:
        if updated_node.name.value != self._fn_name:
            return updated_node
        # Only the decorators: calls in the body may use the same keyword
        decorators = [d.visit(_SetKwarg(self._param, self._make_value())) for d in updated_node.decorators]
        return updated_node.with_changes(decorators=decorators)


class _SetKwarg(cst.CSTTransformer):
    def __init__(self, param: str, value: cst.BaseExpression) -> None:
        self._param = param
        self._value = value

    def leave_Arg(self, original_node: cst.Arg, updated_node: cst.Arg) -> cst.Arg:
        kw = updated_node.keyword
        if kw is not None and kw.value == self._param:
            return updated_node.with_changes(value=self._value)
        return updated_node


def update_decorator_param(source: str, fn_name: str, param: str, value: Any) -> str:
    """Change a kwarg value in a function's decorator without touching anything else."""
    module = cst.parse_module(source)
    transformer = _UpdateDecoratorParam(fn_name, param, value)
    new_module = module.visit(transformer)
    return new_module.code


# ---------------------------------------------------------------------------
# add_stage
# ---------------------------------------------------------------------------

class _AddStage(cst.CSTTransformer):
    """Insert a new nested function definition inside pipeline_fn body."""

    def __init__(self, pipeline_fn: str, stage_code: str) -> None:
        self._pipeline_fn = pipeline_fn
        self._stage_code = stage_code

    def leave_FunctionDef(
        self, original_node: cst.FunctionDef, updated_node: cst.FunctionDef
    ) -> cst.FunctionDef:
        if original_node.name.value != self._pipeline_fn:
            return updated_node

        # Parse the new stage code as a statement
        new_stmt_module = cst.parse_module(self._stage_code)
        new_stmts = new_stmt_module.body

        body = updated_node.body
        if isinstance(body, cst.IndentedBlock):
            existing = list(body.body)
            # Insert before the last statement (usually return)
            insert_pos = max(0, len(existing) - 1)
            new_body = existing[:insert_pos] + list(new_stmts) + existing[insert_pos:]
            updated_body = body.with_changes(body=new_body)
            return updated_node.with_changes(body=updated_body)
        return updated_node


def add_stage(source: str, pipeline_fn: str, stage_code: str) -> str:
    """Insert a new nested function definition inside pipeline_fn body."""
    module = cst.parse_module(source)
    transformer = _AddStage(pipeline_fn, stage_code)
    new_module = module.visit(transformer)
    return new_module.code


# ---------------------------------------------------------------------------
# remove_stage
# ---------------------------------------------------------------------------

class _RemoveStage(cst.CSTTransformer):
    """Remove a nested function definition from pipeline_fn body."""

    def __init__(self, pipeline_fn: str, stage_fn: str) -> None:
        self._pipeline_fn = pipeline_fn
        self._stage_fn = stage_fn
        self._in_target_fn = False

    def visit_FunctionDef(self, node: cst.FunctionDef) -> bool:
        if node.name.value == self._pipeline_fn:
            self._in_target_fn = True
        return True

    def leave_FunctionDef(
        self, original_node: cst.FunctionDef, updated_node: cst.FunctionDef
    ) -> Union[cst.FunctionDef, cst.RemovalSentinel]:
        if original_node.name.value == self._pipeline_fn:
            self._in_target_fn = False
            return updated_node
        if self._in_target_fn and original_node.name.value == self._stage_fn:
            return cst.RemovalSentinel.REMOVE
        return updated_node


def remove_stage(source: str, pipeline_fn: str, stage_fn: str) -> str:
    """Remove a nested function definition from pipeline_fn body."""
    module = cst.parse_module(source)
    transformer = _RemoveStage(pipeline_fn, stage_fn)
    new_module = module.visit(transformer)
    return new_module.code


# ---------------------------------------------------------------------------
# update_chain
# ---------------------------------------------------------------------------

def _build_rshift_chain(names: Sequence[str]) -> cst.BaseExpression:
    """Build a >> chain expression from a list of names."""
    if not names:
        raise ValueError("chain must have at least one element")
    expr: cst.BaseExpression = cst.Name(names[0])
    for name in names[1:]:
        expr = cst.BinaryOperation(
            left=expr,
            operator=cst.RightShift(
                whitespace_before=cst.SimpleWhitespace(" "),
                whitespace_after=cst.SimpleWhitespace(" "),
            ),
            right=cst.Name(name),
        )
    return expr


class _UpdateChain(cst.CSTTransformer):
    """Rewrite the return statement's >> chain in pipeline_fn."""

    def __init__(self, pipeline_fn: str, chain: list[str]) -> None:
        self._pipeline_fn = pipeline_fn
        self._chain = chain
        self._stack: list[str] = []  # enclosing function names

    def visit_FunctionDef(self, node: cst.FunctionDef) -> bool:
        self._stack.append(node.name.value)
        return True

    def leave_FunctionDef(
        self, original_node: cst.FunctionDef, updated_node: cst.FunctionDef
    ) -> cst.FunctionDef:
        self._stack.pop()
        return updated_node

    def leave_Return(
        self, original_node: cst.Return, updated_node: cst.Return
    ) -> cst.Return:
        # Returns of nested stage functions are left alone
        if not self._stack or self._stack[-1] != self._pipeline_fn:
            return updated_node
        new_value = _build_rshift_chain(self._chain)
        return updated_node.with_changes(value=new_value)


def update_chain(source: str, pipeline_fn: str, chain: list[str]) -> str:
    """Rewrite the return statement's >> chain with the given stage name list."""
    module = cst.parse_module(source)
    transformer = _UpdateChain(pipeline_fn, chain)
    new_module = module.visit(transformer)
    return new_module.code
