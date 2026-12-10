"""calculate tool — exact arithmetic without running code.

The expression is parsed with `ast` and only numbers, + - * / // % **,
parentheses, a few constants and whitelisted math functions are evaluated.
"""
import ast
import math
import operator
import re

SUMMARY = "Exact arithmetic: + − × ÷, powers, %, sqrt, log, trig…"
HINT = ("Never do arithmetic in your head: for any calculation with numbers of more than one digit, "
        "call calculate and use its result exactly.")

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "calculate",
        "description": (
            "Evaluate a math expression exactly. ALWAYS call this for any calculation with "
            "multi-digit numbers (addition, multiplication, division, percentages, powers, "
            "roots, logs) — never compute in your head, small mistakes are likely. Write the "
            "whole expression in one call, e.g. 1250000*3+480000. Percentages: '15% of 240' "
            "is 240*15/100. Use the returned number exactly."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": (
                        "e.g. '(1250000 * 3 + 480000) / 12', 'sqrt(2) * 10', '2**64', "
                        "'round(1234.5678, 2)'. Functions: sqrt, cbrt, exp, log (natural, or log(x, base)), "
                        "log10, log2, sin, cos, tan, asin, acos, atan, radians, degrees, abs, round, "
                        "floor, ceil, factorial, gcd, lcm, min, max, hypot. Constants: pi, e, tau."
                    ),
                },
            },
            "required": ["expression"],
        },
    },
}

MAX_LEN = 500
MAX_POW = 10_000          # largest exponent
MAX_DIGITS = 1_000        # largest integer result, in digits
MAX_FACTORIAL = 1_000

_BINOPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_CONSTS = {"pi": math.pi, "e": math.e, "tau": math.tau}


def _factorial(n):
    if n != int(n) or n < 0 or n > MAX_FACTORIAL:
        raise ValueError(f"factorial needs a whole number 0…{MAX_FACTORIAL}")
    return math.factorial(int(n))


_FUNCS = {
    "sqrt": math.sqrt, "cbrt": math.cbrt, "exp": math.exp, "log": math.log, "log10": math.log10,
    "log2": math.log2, "sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin,
    "acos": math.acos, "atan": math.atan, "radians": math.radians, "degrees": math.degrees,
    "abs": abs, "round": round, "floor": math.floor, "ceil": math.ceil, "factorial": _factorial,
    "gcd": math.gcd, "lcm": math.lcm, "min": min, "max": max, "hypot": math.hypot,
}

# Persian/Arabic digits and the symbols people actually type
_NORMALIZE = str.maketrans({
    **{c: str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")},
    **{c: str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")},
    "×": "*", "÷": "/", "^": "**", "٫": ".", "−": "-", "–": "-",
})


def _check_int(v):
    if isinstance(v, int) and abs(v).bit_length() > MAX_DIGITS * 3.33:
        raise ValueError(f"result has more than {MAX_DIGITS} digits")
    return v


def _eval(node):
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.Name) and node.id in _CONSTS:
        return _CONSTS[node.id]
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow):
            if abs(right) > MAX_POW:
                raise ValueError(f"exponent larger than {MAX_POW}")
            # refuse before computing: a big base to a big power is huge
            if (isinstance(left, int) and abs(left) > 1 and isinstance(right, int)
                    and abs(left).bit_length() * abs(right) > MAX_DIGITS * 3.33 + 64):
                raise ValueError(f"result would have more than {MAX_DIGITS} digits")
        return _check_int(_BINOPS[type(node.op)](left, right))
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id in _FUNCS and not node.keywords):
        return _check_int(_FUNCS[node.func.id](*[_eval(a) for a in node.args]))
    raise ValueError(f"not allowed: {ast.unparse(node) if hasattr(ast, 'unparse') else type(node).__name__}")


def _format(v) -> str:
    if isinstance(v, float):
        if math.isfinite(v) and v == int(v) and abs(v) < 1e15:
            return str(int(v))
        return f"{v:.12g}"
    return str(v)


def evaluate(expression: str):
    expr = (expression or "").translate(_NORMALIZE).strip()
    expr = expr.replace("٬", "")
    # 1,250,000 -> 1250000 (thousands separators between digits only)
    while True:
        new = re.sub(r"(\d),(\d{3})(?!\d)", r"\1\2", expr)
        if new == expr:
            break
        expr = new
    if not expr:
        raise ValueError("empty expression")
    if len(expr) > MAX_LEN:
        raise ValueError(f"expression longer than {MAX_LEN} characters")
    return expr, _eval(ast.parse(expr, mode="eval"))


async def execute(expression: str) -> str:
    try:
        expr, value = evaluate(expression)
    except ZeroDivisionError:
        return "Error: division by zero"
    except (SyntaxError, ValueError, TypeError, OverflowError) as e:
        return f"Error: {e}"
    return f"{expr} = {_format(value)}"
