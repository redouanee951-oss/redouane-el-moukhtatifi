"""Black-box Chromium checks in an isolated, short-lived loopback test server.

No provider credentials, no external queries, no access to your real data directory.
"""

import argparse
import os
import socket
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import uvicorn
from playwright.sync_api import expect, sync_playwright

from agent.api import create_app
from agent.core.config import Config


@contextmanager
def serve(tmp: Path):
    ready = threading.Event()

    class Server(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets=sockets)
            ready.set()

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        with patch.dict(
            os.environ, {k: v for k, v in os.environ.items() if not k.startswith("REM_")}, clear=True
        ):
            config = Config(_env_file=None, data_dir=tmp, provider="offline", requests_per_minute=900)
        app = create_app(config)
        server = Server(uvicorn.Config(app, log_level="error", access_log=False, proxy_headers=False))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        assert ready.wait(12), "Server did not start"
        try:
            yield url
        finally:
            server.should_exit = True
            thread.join(8)


def test_app(p, base, shots=None):
    js_errors = []
    external = []
    p.on("pageerror", lambda err: js_errors.append(str(err)))
    p.on("request", lambda r: external.append(r.url) if not r.url.startswith(base) else None)
    p.set_default_timeout(12000)
    expect.set_options(timeout=10000)
    at = p.locator

    def do(action):
        return at(f'[data-do="{action}"]')

    def page(name):
        at(f'#sidebar .nav[data-page="{name}"]').click()
        expect(at(f".{name}-page")).to_be_visible()

    def send(text):
        at("#prompt").fill(text)
        at("#prompt").press("Enter")

    def shot(name):
        if shots:
            shots.mkdir(parents=True, exist_ok=True)
            p.screenshot(path=shots / (name + ".png"), animations="disabled")

    def fill(fields):
        for k, v in fields.items():
            at(f'#modal [name="{k}"]').fill(v)

    def save():
        at('#modal [type="submit"]').click()

    def approve():
        at('#confirm [value="yes"]').click()

    def no_overflow():
        assert p.evaluate(
            """()=>[...document.querySelectorAll('#app,#main,#surface, .landing,.page,.header-start,.chat-width')].every(e=>e.scrollWidth<=e.clientWidth+2)"""
        )

    def new():
        at(".new-chat").click()
        expect(at(".landing")).to_be_visible()

    p.goto(base, wait_until="networkidle")
    expect(at(".suggestion")).to_have_count(4)
    expect(at(".welcome h1")).to_contain_text("مساعدتك")
    no_overflow()
    shot("home")
    do("theme").click()
    expect(at("html")).to_have_attribute("data-theme", "dark")
    do("theme").click()
    do("guide").first.click()
    expect(at("#modal")).to_be_visible()
    do("close").click()
    at(".brand-row .ib").click()
    expect(at("#sidebar")).not_to_be_visible()
    at(".reveal").click()
    print("PASS navigation, light/dark, guide and desktop", flush=True)

    send("احسب ٢٠ × ٣")
    expect(at(".rich").last).to_contain_text("60")
    expect(at(".trace.succeeded")).to_have_count(1)
    at('.history-item.current [data-do="chat-options"]').click()
    do("rename-chat").click()
    fill({"title": "محادثة الحساب"})
    save()
    expect(at("#recent")).to_contain_text("محادثة الحساب")
    do("find-chat").click()
    at("#modal input").fill("الحساب")
    at('#history-dialog [data-do="open-chat"]').first.click()
    expect(at("#modal")).not_to_be_visible()
    new()
    send("احسب 12 * 8 ثم احفظ النتيجة في عدد.txt")
    expect(at(".approval")).to_be_visible()
    expect(at(".payload")).to_contain_text("96")
    shot("permission")
    at('[data-allow="no"]').click()
    expect(at(".trace.cancelled")).to_have_count(1)
    page("files")
    expect(at(".empty")).to_be_visible()
    new()
    send("/write notes.txt\nFirst sentence. Second sentence. Last sentence.")
    at('[data-allow="yes"]').click()
    expect(at(".rich").last).to_contain_text("notes.txt")
    print("PASS calculator, history, rename, denial and single-use approval", flush=True)

    page("files")
    do("open-file").click()
    fill({"content": "One sentence. A test sentence. A third sentence."})
    save()
    approve()
    expect(at("#modal")).not_to_be_visible()
    do("move-file").click()
    fill({"destination": "report/intro.md"})
    save()
    expect(at(".file-title")).to_contain_text("report/intro.md")
    with p.expect_download() as zipped:
        do("archive-files").click()
        approve()
    assert (
        zipped.value.suggested_filename == "workspace.zip" and zipped.value.path().stat().st_size > 100
    )
    do("chat-file").click()
    expect(at(".attached")).to_be_visible()
    at(".send").click()
    expect(at(".rich")).to_contain_text("ملخص استخراجي")
    new()
    at("#attachment-picker").set_input_files(
        {"name": "example.txt", "mimeType": "text/plain", "buffer": b"one two three four"}
    )
    expect(at(".attached")).to_be_visible()
    at(".send").click()
    expect(at(".rich")).to_contain_text("4")
    print("PASS virtual workspace, edit, move, attach, summarize and count", flush=True)

    page("memory")
    at('.page-intro [data-do="add-memory"]').click()
    fill({"title": "الألوان", "content": "البنفسجي"})
    at('[name="kind"]').select_option("preference")
    save()
    expect(at("#memories")).to_contain_text("البنفسجي")
    at(".filter input").fill("أزرق")
    expect(at("#memories .empty")).to_be_visible()
    at(".filter input").fill("")
    do("edit-memory").click()
    fill({"content": "الأزرق"})
    save()
    expect(at("#memories")).to_contain_text("الأزرق")
    do("toggle-recall").click()
    expect(do("toggle-recall")).to_have_attribute("aria-checked", "false")
    do("backup-settings").click()
    with p.expect_download() as ex:
        do("backup").click()
        approve()
    archive = ex.value.path()
    assert archive.stat().st_size > 100
    page("memory")
    do("delete-memory").click()
    approve()
    expect(at("#memories .empty")).to_be_visible()
    do("backup-settings").click()
    at("#backup-picker").set_input_files(archive)
    approve()
    expect(at(".toast").filter(has_text="المتخطّاة").first).to_be_visible()
    page("memory")
    expect(at("#memories")).to_contain_text("الأزرق")
    print("PASS memory create, edit, search, delete, export and restore", flush=True)

    page("tasks")
    at('.page-intro [data-do="add-task"]').click()
    fill({"title": "2+8"})
    save()
    expect(at(".todo .task")).to_have_count(1)
    at(".task select").select_option("doing")
    expect(at(".doing .task")).to_have_count(1)
    shot("tasks")
    do("launch-task").click()
    expect(at("#prompt")).to_have_value("2+8")
    at(".send").click()
    expect(at(".rich")).to_contain_text("10")
    page("tasks")
    expect(at(".task")).to_contain_text("عرض المحادثة")
    at(".task select").select_option("done")
    expect(at(".done .task")).to_have_count(1)
    do("delete-task").click()
    approve()
    expect(at(".task")).to_have_count(0)
    print("PASS task board, launch, association and status", flush=True)

    page("agents")
    expect(at(".agent")).to_have_count(8)
    shot("agents")
    sw = at('[data-do="agent-switch"][data-key="research"]')
    sw.click()
    expect(sw).to_have_attribute("aria-checked", "false")
    sw.click()
    expect(sw).to_have_attribute("aria-checked", "true")
    page("tools")
    shot("tools")
    at('[data-change="tool-policy"][data-key="calculate"]').select_option("ask")
    expect(at('[data-change="tool-policy"][data-key="calculate"]')).to_have_value("ask")
    at('[data-do="try-tool"][data-key="calculate"]').click()
    expect(at("#prompt")).to_have_value("/calc (120 + 35) * 4")
    at(".send").click()
    at('[data-allow="yes"]').click()
    expect(at(".rich")).to_contain_text("620")
    do("go").filter(has_text="سجل النشاط").first.click()
    expect(at(".log-row").first).to_be_visible()
    print("PASS agent and tool policies, audit history", flush=True)

    page("settings")
    at('[data-tab="models"]').click()
    shot("settings")
    at('[data-tab="behavior"]').click()
    at('select[name="language"]').select_option("es")
    at('[data-submit="save-language"] button').click()
    expect(at(".toast").filter(has_text="لغة الردود")).to_be_visible()
    new()
    send("من أنت؟")
    expect(at(".rich")).to_contain_text("Hola")
    new()
    send("/analyze <img src=x onerror=alert(1)> free text")
    expect(at(".rich")).to_be_visible()
    expect(at(".bubble img")).to_have_count(0)
    at('.history-item.current [data-do="chat-options"]').click()
    do("delete-chat").click()
    approve()
    expect(at(".landing")).to_be_visible()
    print("PASS language setting, safe text rendering and chat deletion", flush=True)

    p.set_viewport_size({"width": 390, "height": 844})
    p.reload(wait_until="networkidle")
    expect(at(".landing")).to_be_visible()
    no_overflow()
    shot("phone")
    at(".reveal").click()
    page("agents")
    expect(at("#shade")).not_to_be_visible()
    no_overflow()
    at(".reveal").click()
    page("settings")
    no_overflow()
    shot("mobile-settings")
    at(".reveal").click()
    new()
    send("Hola")
    expect(at(".rich")).to_contain_text("Hola")
    no_overflow()
    assert not js_errors, js_errors
    assert not external, external
    print("PASS mobile drawer, responsive layouts, no JS errors, no external page assets", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--shots", type=Path, help="Optional directory for screenshots of the test workspace"
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp, serve(Path(temp)) as url, sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            test_app(browser.new_page(viewport={"width": 1366, "height": 820}), url, args.shots)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
