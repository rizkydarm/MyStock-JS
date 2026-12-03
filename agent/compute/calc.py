"""Safe AST arithmetic and statistics calculator (zero eval/exec exposure)."""

from __future__ import annotations

import ast
import math
import statistics
from datetime import date
from typing import Any


def _to_float_list(arg: Any) -> list[float]:
    if isinstance(arg, (list, tuple)):
        if not arg:
            raise ValueError("Series argument cannot be empty")
        return [float(x) for x in arg]
    raise ValueError(f"Expected a list/tuple of numbers, got {type(arg).__name__}")


def _fn_ln(x: float) -> float:
    if x <= 0:
        raise ValueError("ln(x) requires x > 0")
    return math.log(float(x))


def _fn_log(x: float, base: float = 10.0) -> float:
    if x <= 0 or base <= 0 or base == 1:
        raise ValueError("log(x, base) requires x > 0, base > 0, base != 1")
    return math.log(float(x), float(base))


def _fn_sqrt(x: float) -> float:
    if x < 0:
        raise ValueError("sqrt(x) requires x >= 0")
    return math.sqrt(float(x))


def _fn_exp(x: float) -> float:
    if abs(float(x)) > 700:
        raise ValueError("exp(x) argument out of range")
    return math.exp(float(x))


def _fn_round(x: float, ndigits: int = 0) -> float:
    return float(round(float(x), int(ndigits)))


def _fn_min(*args: Any) -> float:
    if len(args) == 1 and isinstance(args[0], (list, tuple)):
        return float(min(_to_float_list(args[0])))
    if not args:
        raise ValueError("min() requires at least 1 argument")
    return float(min(float(a) for a in args))


def _fn_max(*args: Any) -> float:
    if len(args) == 1 and isinstance(args[0], (list, tuple)):
        return float(max(_to_float_list(args[0])))
    if not args:
        raise ValueError("max() requires at least 1 argument")
    return float(max(float(a) for a in args))


def _fn_sum(arg: Any) -> float:
    return float(sum(_to_float_list(arg)))


def _fn_mean(arg: Any) -> float:
    vals = _to_float_list(arg)
    return float(statistics.mean(vals))


def _fn_median(arg: Any) -> float:
    vals = _to_float_list(arg)
    return float(statistics.median(vals))


def _fn_stdev(arg: Any) -> float:
    vals = _to_float_list(arg)
    if len(vals) < 2:
        raise ValueError("stdev() requires at least 2 observations")
    return float(statistics.stdev(vals))


def _fn_var(arg: Any) -> float:
    vals = _to_float_list(arg)
    if len(vals) < 2:
        raise ValueError("var() requires at least 2 observations")
    return float(statistics.variance(vals))


def _fn_count(arg: Any) -> int:
    if isinstance(arg, (list, tuple)):
        return len(arg)
    raise ValueError("count() expects a list/tuple")


def _fn_first(arg: Any) -> float:
    return float(_to_float_list(arg)[0])


def _fn_last(arg: Any) -> float:
    return float(_to_float_list(arg)[-1])


def _fn_pct_change(*args: Any) -> float:
    if len(args) == 1 and isinstance(args[0], (list, tuple)):
        vals = _to_float_list(args[0])
        if len(vals) < 2:
            raise ValueError("pct_change(series) requires at least 2 observations")
        base, cur = vals[0], vals[-1]
    elif len(args) == 2:
        cur = float(args[0])
        base = float(args[1])
    else:
        raise ValueError("pct_change expects (series) or (new_value, old_value)")
    if base == 0.0:
        raise ValueError("pct_change base value cannot be zero")
    return (cur - base) / base


_FUNCTIONS: dict[str, Any] = {
    "abs": lambda x: abs(float(x)),
    "sqrt": _fn_sqrt,
    "ln": _fn_ln,
    "log": _fn_log,
    "exp": _fn_exp,
    "round": _fn_round,
    "min": _fn_min,
    "max": _fn_max,
    "sum": _fn_sum,
    "mean": _fn_mean,
    "stdev": _fn_stdev,
    "count": _fn_count,
    "first": _fn_first,
    "last": _fn_last,
    "pct_change": _fn_pct_change,
    "var": _fn_var,
    "median": _fn_median,
}

_CONSTANTS: dict[str, float] = {
    "pi": math.pi,
    "e": math.e,
}


def _eval_node(node: ast.AST, env: dict[str, Any]) -> Any:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, env)

    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ValueError(f"Unsupported literal constant: {node.value!r}")
        return float(node.value)

    if isinstance(node, ast.Name):
        if node.id in env:
            return env[node.id]
        if node.id in _CONSTANTS:
            return _CONSTANTS[node.id]
        raise ValueError(f"Unknown variable: {node.id!r}")

    if isinstance(node, ast.List):
        return [_eval_node(el, env) for el in node.elts]

    if isinstance(node, ast.Tuple):
        return tuple(_eval_node(el, env) for el in node.elts)

    if isinstance(node, ast.UnaryOp):
        val = _eval_node(node.operand, env)
        if not isinstance(val, (int, float)):
            raise ValueError("Unary operator requires numeric operand")
        if isinstance(node.op, ast.UAdd):
            return +float(val)
        if isinstance(node.op, ast.USub):
            return -float(val)
        raise ValueError(f"Unsupported unary operator: {type(node.op).__name__}")

    if isinstance(node, ast.BinOp):
        left = _eval_node(node.left, env)
        right = _eval_node(node.right, env)
        if not isinstance(left, (int, float)) or not isinstance(right, (int, float)):
            raise ValueError("Binary arithmetic requires numeric operands")
        lf = float(left)
        rf = float(right)
        if isinstance(node.op, ast.Add):
            return lf + rf
        if isinstance(node.op, ast.Sub):
            return lf - rf
        if isinstance(node.op, ast.Mult):
            return lf * rf
        if isinstance(node.op, ast.Div):
            if rf == 0.0:
                raise ValueError("Division by zero")
            return lf / rf
        if isinstance(node.op, ast.FloorDiv):
            if rf == 0.0:
                raise ValueError("Floor division by zero")
            return lf // rf
        if isinstance(node.op, ast.Mod):
            if rf == 0.0:
                raise ValueError("Modulo by zero")
            return lf % rf
        if isinstance(node.op, ast.Pow):
            if abs(rf) > 1000:
                raise ValueError("Exponent magnitude too large")
            return lf**rf
        raise ValueError(f"Unsupported binary operator: {type(node.op).__name__}")

    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name):
            raise ValueError("Only direct function calls are allowed")
        if node.keywords:
            raise ValueError("Keyword arguments are not supported in calc expressions")
        fn_name = node.func.id
        if fn_name not in _FUNCTIONS:
            raise ValueError(f"Unsupported function: {fn_name!r}")
        args = [_eval_node(a, env) for a in node.args]
        return _FUNCTIONS[fn_name](*args)

    raise ValueError(f"Unsupported expression syntax: {type(node).__name__}")


def _validate_variables(variables: dict[str, Any] | None) -> dict[str, Any]:
    if not variables:
        return {}
    cleaned: dict[str, Any] = {}
    for key, val in variables.items():
        if not isinstance(key, str) or not key.isidentifier():
            raise ValueError(f"Invalid variable name: {key!r}")
        if isinstance(val, (list, tuple)):
            cleaned[key] = [float(x) for x in val]
        elif isinstance(val, (int, float)) and not isinstance(val, bool):
            cleaned[key] = float(val)
        else:
            raise ValueError(f"Variable {key!r} must be numeric or list of numbers")
    return cleaned


def evaluate_calc(
    expression: str,
    variables: dict[str, Any] | None = None,
    as_of_date: str | None = None,
) -> dict[str, Any]:
    """Safely evaluate an arithmetic/statistical expression via AST whitelisting."""
    if not isinstance(expression, str) or not expression.strip():
        raise ValueError("Expression must be a non-empty string")
    normalized = expression.strip().replace("^", "**")
    try:
        tree = ast.parse(normalized, mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"Invalid expression syntax: {exc}") from exc

    env = _validate_variables(variables)
    result = _eval_node(tree, env)
    if isinstance(result, float) and (math.isnan(result) or math.isinf(result)):
        raise ValueError("Calculation produced non-finite result")

    return {
        "expression": expression,
        "result": result,
        "variables": env,
        "source": "local_compute",
        "as_of_date": as_of_date or date.today().isoformat(),
        "label": "computed",
    }
