import asyncio
import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import decide, local, reply, submit

from agent.agents.files import project_files
from agent.agents.planner import Planner
from agent.agents.verifier import Verifier
from agent.core import Problem
from agent.core.languages import detect
from agent.core.models import ChatInput, FileInput
from agent.tools import Outcome, ToolManager, sandbox
from agent.tools.calculator import calculate
from agent.tools.documents import summarize


@pytest.mark.parametrize(
    ("expression", "value"),
    [
        ("2*(3+6)-7", "11"),
        ("٠٫٥ + ١", "1.5"),
        ("0.1+0.2", "0.3"),
        ("5^3", "125"),
        ("45 % 7", "3"),
        ("(9×2)÷4", "4.5"),
        ("2**-2", "0.25"),
        ("1,4+5", "6.4"),
        ("0", "0"),
    ],
)
def test_decimal_interpreter(expression, value):
    assert calculate(expression) == value


@pytest.mark.parametrize(
    "expression",
    [
        "abs(-2)",
        "1/0",
        "().__class__",
        "1e30",
        "2^10000",
        "2**(2**100)",
        "4 +",
        "9" * 257,
        "1 + " * 40 + "1",
        "2**0.5",
        "[1]",
        "3<<2",
    ],
)
def test_math_rejects_non_arithmetic_and_excess(expression):
    with pytest.raises(Problem):
        calculate(expression)


@pytest.mark.parametrize(
    ("phrase", "lang", "route"),
    [
        ("احسب ٢ + ٤", "ar", "calculate"),
        ("عافاك شحال هي 7 × 2؟", "ary", "calculate"),
        ("Calcule 12 + 5", "fr", "calculate"),
        ("Calculate 9-3", "en", "calculate"),
        ("¿Cuánto es 15 + 5?", "es", "calculate"),
        ("قلب ليا على الرباط", "ary", "search"),
        ("لخّص هذا النص: الوقت كالسيف.", "ar", "summarize"),
        ("Souviens-toi que je préfère le thé", "fr", "remember"),
        ("Crea una tarea: Estudiar", "es", "create_task"),
        ("Write a Python function", "en", "code"),
        ("Search for SQLite", "en", "search"),
        ("من أنت؟", "ar", "identity"),
        ("شكون نتا؟", "ary", "identity"),
        ("Qui es-tu ?", "fr", "identity"),
        ("¿Quién eres?", "es", "identity"),
        ("Who are you?", "en", "identity"),
    ],
)
def test_multilingual_routing(phrase, lang, route):
    assert detect(phrase) == lang
    assert Planner._natural(phrase)[0].tool == route
    assert detect(phrase, "es") == "es"


def test_deterministic_chaining_and_planner_limits():
    planner = Planner(ToolManager())
    steps = planner.build(ChatInput(message="اقرأ notes.txt ثم لخصه"))
    assert [s.tool for s in steps] == ["read_file", "summarize"] and steps[1].previous
    with pytest.raises(Problem, match="plan_limit"):
        planner.build(ChatInput(message=" |> ".join(["/calc 1"] * 7)))
    with pytest.raises(Problem, match="unknown_command"):
        planner.build(ChatInput(message="/unknown"))


def test_extract_returns_a_real_subset():
    text = "Mars is a planet. My bicycle is yellow. Mars has two moons. We studied Mars. Apples are red."
    snippet = summarize(text, "en").splitlines()[2:]
    assert len(snippet) == 2
    assert all(line[2:] in text for line in snippet)


def test_verification_rejects_false_claims():
    for result in [
        Outcome("", "response"),
        Outcome("ok", "digest", ("a", "b")),
        Outcome("ok", "persisted"),
    ]:
        with pytest.raises(Problem, match="verification_failed"):
            Verifier().review(result)


@pytest.mark.parametrize(
    "name",
    [
        "../private.txt",
        "/etc/config.ini",
        "dir/../abc.txt",
        "dir\\t.txt",
        ".env",
        "zero\0.txt",
        "C:/data.txt",
        "a/.config.json",
        "test.exe",
        "x//y.py",
        "a\u202eb.txt",
    ],
)
def test_paths_never_leave_logical_workspace(name):
    with pytest.raises(ValueError):
        FileInput(path=name, content="abc")


def test_file_size_is_bytes_not_characters():
    from agent.core.models import MAX_FILE

    with pytest.raises(ValueError):
        FileInput(path="تقرير.md", content="ذ" * (MAX_FILE // 2 + 1000))


def test_code_static_review_and_failure(client):
    r = submit(client, "/check import math\nclass Hello: pass\ndef func():\n    return math.pi")
    assert r["status"] == "succeeded" and all(
        name in reply(client, r) for name in ("math", "Hello", "func")
    )
    bad = submit(client, "/check def x(:\n  pass")
    assert bad["error"] == "invalid_code" and "1" in reply(client, bad)
    closed = submit(client, "/test print(42)")
    assert closed["error"] == "sandbox_unavailable"


def test_scaffold_is_a_working_python_project(tmp_path):
    for f in project_files("wordstats"):
        (tmp_path / Path(f["path"]).name).write_text(f["content"], encoding="utf-8")
    test = subprocess.run(
        [sys.executable, "-m", "unittest"], cwd=tmp_path, capture_output=True, timeout=12, check=False
    )
    assert test.returncode == 0 and b"Ran 2 tests" in test.stderr
    with pytest.raises(Problem):
        project_files("not-a-slug")


@pytest.mark.skipif(
    os.getenv("REM_TEST_SANDBOX") != "1" or not sandbox.available(),
    reason="opt-in Linux sandbox tests: REM_TEST_SANDBOX=1, bubblewrap required",
)
def test_isolated_interpreter_has_no_host_context(tmp_path, monkeypatch):
    monkeypatch.setenv("HOST_ONLY", "never_in_child")
    code = """import os, socket, math
assert not os.getenv('HOST_ONLY')
assert not os.path.exists('/etc/passwd')
assert not os.path.exists('/home')
try:
    os.fork()
except PermissionError:
    pass
else:
    raise AssertionError('unexpected process creation capability')
try:
    socket.socket()
except PermissionError:
    print('isolated')
else:
    raise AssertionError('unexpected network capability')
assert math.sqrt(9)==3
"""
    status, text = asyncio.run(sandbox.run_python(code))
    assert status == 0 and text.strip() == "isolated"
    with local(tmp_path, enable_sandbox=True) as c:
        waiting = submit(c, "/test print(40 + 2)")
        assert waiting["preview"]["args"]["code"] == "print(40 + 2)"
        result = decide(c, waiting)
        assert result["status"] == "succeeded" and "42" in reply(c, result)
        err = decide(c, submit(c, "/test assert False"))
        assert err["error"] == "test_failed"


@pytest.mark.skipif(
    os.getenv("REM_TEST_SANDBOX") != "1" or not sandbox.available(),
    reason="opt-in Linux sandbox tests: REM_TEST_SANDBOX=1, bubblewrap required",
)
def test_sandbox_oversize_and_wall_timeout():
    with pytest.raises(Problem, match="code_too_long"):
        asyncio.run(sandbox.run_python("x" * 24001))
    with pytest.raises(Problem, match="sandbox_timeout"):
        asyncio.run(sandbox.run_python("import time; time.sleep(12)"))
