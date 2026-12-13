"""Safe arithmetic for the `{expr: ...}` template form of cardkit.

    {expr: row(rail_1v8.worst) - row(rail_1v8.limit_val):.1f}
    {expr: max(data(sim/x.json#t7_1v8.slow), 0) * 1000:.0f}

Operands: `row(id.field)` (numeric field of a coverage.yaml row: typ, worst, limit_val, lo, hi, margin, margin_rel,
uncertainty), `data(file#key)` (a number in a JSON or YAML file), `fact(name)` (a number in build/facts.json) and numeric
literals. Operators: + - * / ** and parentheses, unary +/-; functions: min, max, abs, round. Nothing else is evaluated:
the text is parsed with `ast` and walked against a whitelist, so a name, attribute, subscript or other call is an error.
An optional `:format` (`.1f`, `.0f`, `.3g`, `.1%`, `+.1f`, `d`) ends the body; with none the number prints with 2 decimals.
"""
from __future__ import annotations

import ast
import operator
import re
from typing import Any, Callable

_ACCESS = re.compile(r"\b(row|data|fact)\(([^()]*)\)")
_FMT = re.compile(r"^[<>^]?[+\- ]?[,]?\d*(\.\d+)?[feEgG%d]$")
_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow}
_UN = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_FUNCS: dict[str, Callable] = {"min": min, "max": max, "abs": abs, "round": round}


class ExprError(ValueError):
    pass


def split_format(body: str) -> tuple[str, str | None]:
    """Split 'a - b:.1f' into ('a - b', '.1f'); the last ':' is a format only when it looks like one."""
    if ":" in body:
        head, tail = body.rsplit(":", 1)
        tail = tail.strip()
        if _FMT.match(tail):
            return head, tail
    return body, None


def evaluate(text: str, access: Callable[[str, str], Any]) -> float:
    """Evaluate the arithmetic `text`; `access(kind, arg)` returns the number behind row(...), data(...), fact(...)."""
    names: dict[str, float] = {}

    def sub(m: re.Match) -> str:
        key = f"_v{len(names)}"
        try:
            val = access(m.group(1), m.group(2).strip())
            names[key] = float(val)
        except Exception as exc:
            raise ExprError(f"{m.group(1)}({m.group(2).strip()}): {exc}") from exc
        return key

    src = _ACCESS.sub(sub, text.strip())
    if not src:
        raise ExprError("empty expression")
    try:
        tree = ast.parse(src, mode="eval")
    except SyntaxError as exc:
        raise ExprError(f"cannot parse '{text.strip()}'") from exc

    def walk(n: ast.AST) -> float:
        if isinstance(n, ast.Expression):
            return walk(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return n.value
        if isinstance(n, ast.Name) and n.id in names:
            return names[n.id]
        if isinstance(n, ast.BinOp) and type(n.op) in _BIN:
            return _BIN[type(n.op)](walk(n.left), walk(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _UN:
            return _UN[type(n.op)](walk(n.operand))
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUNCS and not n.keywords):
            return _FUNCS[n.func.id](*[walk(a) for a in n.args])
        raise ExprError(f"'{ast.unparse(n)}' is not allowed (numbers, + - * / **, parentheses, min, max, abs, round, "
                        f"row(), data(), fact())")

    try:
        return walk(tree)
    except ZeroDivisionError as exc:
        raise ExprError("division by zero") from exc
    except OverflowError as exc:
        raise ExprError("overflow") from exc


def render(body: str, access: Callable[[str, str], Any]) -> str:
    """Evaluate `expr[:format]` to text."""
    expr, fmt = split_format(body)
    val = evaluate(expr, access)
    if fmt:
        return format(val, fmt)
    s = f"{val:.2f}"
    return "0" if re.fullmatch(r"-0\.?0*", s) else s
