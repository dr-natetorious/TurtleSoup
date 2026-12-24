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
        self._in_target_fn = False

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

    def visit_FunctionDef(self, node: cst.FunctionDef) -> bool:
        self._in_target_fn = node.name.value == self._fn_name
        return True

    def leave_FunctionDef(
        self, original_node: cst.FunctionDef, updated_node: cst.FunctionDef
    ) -> cst.FunctionDef:
        self._in_target_fn = False
        return updated_node

    def leave_Arg(self, original_node: cst.Arg, updated_node: cst.Arg) -> cst.Arg:
        if not self._in_target_fn:
            return updated_node
        kw = updated_node.keyword
        if kw is not None and kw.value == self._param:
            return updated_node.with_changes(value=self._make_value())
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
        self._in_target_fn = False

    def visit_FunctionDef(self, node: cst.FunctionDef) -> bool:
        if node.name.value == self._pipeline_fn:
            self._in_target_fn = True
        return True

    def leave_FunctionDef(
        self, original_node: cst.FunctionDef, updated_node: cst.FunctionDef
    ) -> cst.FunctionDef:
        if original_node.name.value == self._pipeline_fn:
            self._in_target_fn = False
        return updated_node

    def leave_Return(
        self, original_node: cst.Return, updated_node: cst.Return
    ) -> cst.Return:
        if not self._in_target_fn:
            return updated_node
        new_value = _build_rshift_chain(self._chain)
        return updated_node.with_changes(value=new_value)


def update_chain(source: str, pipeline_fn: str, chain: list[str]) -> str:
    """Rewrite the return statement's >> chain with the given stage name list."""
    module = cst.parse_module(source)
    transformer = _UpdateChain(pipeline_fn, chain)
    new_module = module.visit(transformer)
    return new_module.code


# ---------------------------------------------------------------------------
# extract_chain
# ---------------------------------------------------------------------------

def _collect_chain_names(expr: cst.BaseExpression) -> list[str]:
    if isinstance(expr, cst.BinaryOperation) and isinstance(expr.operator, cst.RightShift):
        return _collect_chain_names(expr.left) + _collect_chain_names(expr.right)
    if isinstance(expr, cst.Name):
        return [expr.value]
    return []


class _ExtractChain(cst.CSTTransformer):
    """Read (but do not modify) the >> chain from pipeline_fn's return statement."""

    def __init__(self, pipeline_fn: str) -> None:
        self._pipeline_fn = pipeline_fn
        self._in_target_fn = False
        self._param_names: set[str] = set()
        self.chain: list[str] = []

    def visit_FunctionDef(self, node: cst.FunctionDef) -> bool:
        if node.name.value == self._pipeline_fn:
            self._in_target_fn = True
            for param in node.params.params:
                self._param_names.add(param.name.value)
        return True

    def leave_FunctionDef(
        self, original_node: cst.FunctionDef, updated_node: cst.FunctionDef
    ) -> cst.FunctionDef:
        if original_node.name.value == self._pipeline_fn:
            self._in_target_fn = False
        return updated_node

    def leave_Return(
        self, original_node: cst.Return, updated_node: cst.Return
    ) -> cst.Return:
        if not self._in_target_fn or original_node.value is None:
            return updated_node
        names = _collect_chain_names(original_node.value)
        # Filter out parameter names — they're input variables, not stages
        self.chain = [n for n in names if n not in self._param_names]
        return updated_node


def extract_chain(source: str, pipeline_fn: str) -> list[str]:
    """Return ordered stage names from a pipeline function's >> return statement.

    Parameter names (input variables passed into the pipeline) are excluded.
    Returns [] if the function is not found or has no >> chain.
    """
    module = cst.parse_module(source)
    extractor = _ExtractChain(pipeline_fn)
    module.visit(extractor)
    return extractor.chain


# ---------------------------------------------------------------------------
# dag_to_python
# ---------------------------------------------------------------------------

def dag_to_python(graph: dict, fn_name: str) -> str:
    """Convert a canvas graph (nodes + edges) to pipeline.py source.

    Generates a @pipeline function that uses >> and pipeline.merge() to express
    the DAG topology. Linear chains get the compact form; branching graphs use
    per-node variable assignments so the executor can fan-out and fan-in.
    """
    nodes: list[dict] = graph.get("nodes", [])
    edges: list[dict] = graph.get("edges", [])

    if not nodes:
        return (
            f"from turtle_server.decorators import pipeline\n\n"
            f"@pipeline\ndef {fn_name}():\n    pass\n"
        )

    node_map = {n["id"]: n for n in nodes}
    node_order = {n["id"]: i for i, n in enumerate(nodes)}
    out_adj: dict[str, list[str]] = {n["id"]: [] for n in nodes}
    in_adj: dict[str, list[str]] = {n["id"]: [] for n in nodes}

    for e in edges:
        src = e.get("source", "")
        tgt = e.get("target", "")
        if src in out_adj and tgt in in_adj:
            out_adj[src].append(tgt)
            in_adj[tgt].append(src)

    # Kahn's topo sort, stable by original node insertion order
    in_deg = {nid: len(parents) for nid, parents in in_adj.items()}
    queue: list[str] = sorted(
        [nid for nid in node_map if in_deg[nid] == 0],
        key=lambda x: node_order[x],
    )
    topo: list[str] = []
    while queue:
        nid = queue.pop(0)
        topo.append(nid)
        for child in sorted(out_adj[nid], key=lambda x: node_order[x]):
            in_deg[child] -= 1
            if in_deg[child] == 0:
                queue.append(child)

    # Linear when every node has at most one incoming and one outgoing edge
    is_linear = all(
        len(out_adj[nid]) <= 1 and len(in_adj[nid]) <= 1
        for nid in node_map
    )

    header = "from turtle_server.decorators import pipeline\n\n@pipeline\n"

    def _stage_call(nid: str) -> str:
        """Emit pipeline.stage(fn, retry=N, timeout_s=T) for a node."""
        d = node_map[nid]["data"]
        fn = d["fnName"]
        retry = int(d.get("retry", 1))
        timeout_s = int(d.get("timeoutS", 60))
        return f"pipeline.stage({fn}, retry={retry}, timeout_s={timeout_s})"

    if is_linear:
        chain = " >> ".join(_stage_call(nid) for nid in topo)
        return f"{header}def {fn_name}(data):\n    return data >> {chain}\n"

    # Branching graph: assign one variable per topo-ordered node
    var_for: dict[str, str] = {}
    stmts: list[str] = []
    topo_idx = {nid: i for i, nid in enumerate(topo)}

    for i, nid in enumerate(topo):
        sc = _stage_call(nid)
        parents = in_adj[nid]
        var = f"s{i}"
        var_for[nid] = var

        if not parents:
            stmts.append(f"    {var} = data >> {sc}")
        elif len(parents) == 1:
            p_var = var_for[parents[0]]
            stmts.append(f"    {var} = {p_var} >> {sc}")
        else:
            sorted_parents = sorted(parents, key=lambda p: topo_idx[p])
            p_vars = ", ".join(var_for[p] for p in sorted_parents)
            stmts.append(f"    {var} = pipeline.merge([{p_vars}]) >> {sc}")

    last_var = var_for[topo[-1]]
    stmts.append(f"    return {last_var}")
    body = "\n".join(stmts) + "\n"
    return f"{header}def {fn_name}(data):\n{body}"
