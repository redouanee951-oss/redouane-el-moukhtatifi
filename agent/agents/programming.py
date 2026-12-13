"""Programming specialist: code-generation instructions, static inspection and isolated tests."""

import ast
import re

from agent.core import Problem
from agent.core.languages import label
from agent.tools import Outcome, Tool, ToolManager, sandbox

CODE_DIRECTIVE = (
    "Write working source code in a fenced code block with the language. Include a small test. "
    "Do not say that tests were run. Explain assumptions briefly."
)


def extract_code(raw: str):
    block = re.search(r"```(?:python|py)?[ \t]*\n(.*?)```", raw, flags=re.S | re.I)
    return block.group(1) if block else raw


def prepare(step, lang):
    code = extract_code(step.text)
    if not code.strip() or len(code.encode()) > 24_000:
        raise Problem("code_too_long", 422)
    return {"code": code}


async def inspect_code(args, lang):
    src = args["code"]
    # Never compile to a code object or execute user code in this process.
    try:
        tree = ast.parse(src, mode="exec")
    except SyntaxError as e:
        return Outcome(
            f"{label(lang, 'syntax_err')} {e.lineno}: {e.msg}", "syntax", error="invalid_code"
        )
    except (RecursionError, ValueError, MemoryError) as exc:
        raise Problem("invalid_code", 422) from exc
    functions = []
    classes = []
    imports = []
    review = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.append(node.name)
        elif isinstance(node, ast.ClassDef):
            classes.append(node.name)
        elif isinstance(node, ast.Import):
            imports.extend(x.name for x in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.append(node.module or ".")
        elif isinstance(node, ast.Call):
            name = getattr(node.func, "id", getattr(node.func, "attr", ""))
            if name in {"eval", "exec", "open", "system", "popen", "run", "__import__"}:
                review.append(f"{name} (L{node.lineno})")
    lines = [
        f"**{label(lang, 'syntax')}** · Python AST",
        f"- {label(lang, 'lines')}: {len(src.splitlines())}",
    ]
    for key, items in [
        ("functions", functions),
        ("classes", classes),
        ("imports", imports),
        ("review", review),
    ]:
        lines.append(f"- {label(lang, key)}: " + (", ".join(items[:32]) or "—"))
    return Outcome("\n".join(lines), "syntax")


async def execute_test(args, lang):
    status, text = await sandbox.run_python(args["code"])
    title = label(lang, "passed") if status == 0 else f"{label(lang, 'exit')}: {status}"
    return Outcome(
        f"**{title}**\n\n```text\n{text.strip()}\n```",
        "isolated",
        error="test_failed" if status else None,
    )


def register(manager: ToolManager, allow_sandbox: bool):
    manager.add(
        Tool(
            "analyze_code",
            "مراجعة Python",
            "code",
            "تحليل شجرة البنية والاعتمادات والأخطاء دون تشغيل.",
            "/check def double(x):\n    return x * 2",
            "local",
            prepare,
            inspect_code,
        ),
        Tool(
            "test_code",
            "اختبار Python المعزول",
            "code",
            "تشغيل محدود بوقت وذاكرة دون شبكة في Bubblewrap على Linux.",
            '/test assert sum([1, 2, 3]) == 6\nprint("OK")',
            "execute",
            prepare,
            execute_test,
            available=allow_sandbox and sandbox.available(),
        ),
    )
