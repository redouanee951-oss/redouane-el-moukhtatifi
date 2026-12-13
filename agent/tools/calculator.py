"""A bounded decimal interpreter, with no eval, imports, attributes or function calls."""

import ast
import decimal
import operator
import re
import unicodedata
from decimal import Decimal

from agent.core import Problem
from agent.core.languages import label
from agent.core.models import Step

from . import Outcome, Tool

OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}


def calculate(expression: str) -> str:
    if len(expression) > 256:
        raise Problem("calculation_limit", 422)
    expr = "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in expression)
    expr = expr.translate(
        str.maketrans({"×": "*", "÷": "/", "^": "**", "−": "-", "٫": ".", ",": "."})
    ).strip()
    if not re.fullmatch(r"[0-9.\s+/*%()-]+", expr):
        raise Problem("bad_expression", 422)

    def visit(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return Decimal(ast.get_source_segment(expr, node))
        if isinstance(node, ast.UnaryOp) and type(node.op) in (ast.UAdd, ast.USub):
            value = visit(node.operand)
            return -value if isinstance(node.op, ast.USub) else value
        if isinstance(node, ast.BinOp):
            a, b = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Pow):
                if b != int(b) or abs(b) > 100:
                    raise Problem("calculation_limit", 422)
                return a ** int(b)
            if type(node.op) in OPS:
                return OPS[type(node.op)](a, b)
        raise Problem("bad_expression", 422)

    try:
        tree = ast.parse(expr, mode="eval")
        if sum(1 for _ in ast.walk(tree)) > 90:
            raise Problem("calculation_limit", 422)
        with decimal.localcontext() as ctx:
            ctx.prec, ctx.Emax, ctx.Emin = 32, 128, -128
            ctx.traps[decimal.Underflow] = True
            v = +visit(tree.body)
            if not v.is_finite():
                raise Problem("bad_expression", 422)
            return format(v.normalize(), "f") if v else "0"
    except (ValueError, decimal.DecimalException, SyntaxError, RecursionError, OverflowError) as e:
        raise Problem("bad_expression", 422) from e


def prepare(step: Step, lang: str):
    return {"expression": step.text}


async def run(args: dict, lang: str):
    value = calculate(args["expression"])
    return Outcome(f"{label(lang, 'result')}: **{value}**", "numeric")


calculator = Tool(
    "calculate",
    "الآلة الحاسبة",
    "tools",
    "عمليات عشرية وأقواس وقوى دون تشغيل شيفرة.",
    "/calc (120 + 35) * 4",
    "local",
    prepare,
    run,
)
