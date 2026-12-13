"""Chromium UI test with the real APK assets and engine. Only the platform endpoints are simulated.

Pass --apk to inspect the packaged version instead of the working tree.
"""

import argparse
import base64
import json
import mimetypes
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
from rem_mobile import MobileRuntime

ORIGIN = "https://appassets.androidplatform.net"
ROOT = Path(__file__).resolve().parents[2]
APK_ASSETS = ROOT / "android/app/src/main/assets"
DESKTOP = ROOT / "agent/web"


class NoKey:
    def hasSecret(self):
        return False


def exercise(tmp, apk, output):
    engine = MobileRuntime(str(tmp / "state"), str(tmp / "transfer"), NoKey())
    saved = {}
    errors = []
    external = []
    if output:
        output.mkdir(exist_ok=True, parents=True)

    def request(op, raw):
        if op == "api":
            return engine.request(raw)
        data = json.loads(raw)
        if op == "pick":
            body = "كلمة " * 6500
            result = {"name": "notes.txt", "base64": base64.b64encode(body.encode()).decode()}
        elif op == "save":
            name = data["filename"]
            if "ticket" in data:
                ticket = engine.transfer / data["ticket"]
                saved[name] = ticket.read_bytes()
                ticket.unlink()
            else:
                saved[name] = data["content"].encode()
            result = True
        else:
            assert op == "theme"
            result = True
        return json.dumps({"result": result})

    def load(route):
        url = route.request.url
        if not url.startswith(ORIGIN + "/"):
            external.append(url)
            return route.abort()
        path = urlsplit(url).path.removeprefix("/static/")
        if path == "/":
            path = "mobile.html"
        if "/" in path and not path.startswith("assets/") or ".." in path:
            return route.abort()
        if apk:
            with zipfile.ZipFile(apk) as z:
                raw = z.read("assets/" + path)
        else:
            raw = next(
                base / path for base in (APK_ASSETS, DESKTOP) if (base / path).is_file()
            ).read_bytes()
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        policy = (
            "default-src 'none'; connect-src 'none'; script-src 'self'; img-src 'self' data:; "
            "font-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; form-action 'self'; "
            "base-uri 'none'; frame-src 'none'; frame-ancestors 'none'; worker-src 'none'"
        )
        route.fulfill(
            status=200,
            body=raw,
            content_type=mime,
            headers={"Content-Security-Policy": policy, "X-Content-Type-Options": "nosniff"},
        )

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        p = browser.new_page(
            viewport={"width": 390, "height": 790}, is_mobile=True, has_touch=True, device_scale_factor=1
        )
        p.set_default_timeout(13000)
        expect.set_options(timeout=11000)
        p.on("pageerror", lambda exc: errors.append(str(exc)))
        p.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
        p.route("**/*", load)
        p.expose_function("platformRequest", request)
        p.add_init_script("""window.addEventListener('load', () => {
          const pipe = new MessageChannel(); let input = '';
          pipe.port1.onmessage = async ({data}) => {
            input+=data.slice(1);
            if(data[0]==='+')return;
            const [id,action,...body] = input.split(':'); input='';
            const text = id+':'+await window.platformRequest(action,body.join(':'));
            for (let k=0;k<text.length;k+=32768)
              pipe.port1.postMessage((k+32768<text.length ? '+' : '.') + text.slice(k,k+32768));
          };
          window.postMessage('rem:port',location.origin,[pipe.port2]);
        })""")
        at = p.locator

        def shot(stem):
            if output:
                p.evaluate("document.fonts.ready")
                p.screenshot(path=output / (stem + ".png"), animations="disabled")

        def no_overflow():
            assert p.evaluate(
                """()=>[...document.querySelectorAll('#app, #main, #surface, .landing, .page, .header-start, .chat-width')].every(e=>e.scrollWidth<=e.clientWidth+2)"""
            )

        def back():
            assert p.evaluate("window.remBack()")

        def send(text):
            at("#prompt").fill(text)
            at(".send").click()

        try:
            p.goto(ORIGIN + "/")
            expect(at("#prompt")).to_be_visible()
            expect(at(".suggestion")).to_have_count(4)
            shot("home")
            for w, h in [(320, 585), (360, 672), (360, 360), (412, 846), (780, 363), (770, 1024)]:
                p.set_viewport_size({"width": w, "height": h})
                no_overflow()
                expect(at(".send")).to_be_visible()
            p.set_viewport_size({"width": 360, "height": 672})
            shot("compact")
            at('[data-do="theme"]').click()
            expect(at("html")).to_have_attribute("data-theme", "dark")
            shot("dark")
            at('[data-do="theme"]').click()
            at(".reveal").click()
            expect(at("body")).to_have_class("drawer")
            back()
            print("PASS boot, 6 sizes, dark theme and Android back", flush=True)
            at(".device-tip button").click()
            expect(at("#model-library")).to_be_visible()
            expect(at("#ml-total")).to_contain_text("32")
            no_overflow()
            shot("library")
            at('[data-do="ml-tab"][data-key="cloud"]').click()
            expect(at("#ml-total")).to_contain_text("980")
            no_overflow()
            at('[data-do="model-settings"]').click()
            expect(at(".settings-page")).to_be_visible()
            no_overflow()
            shot("settings")
            at('[data-do="device-addresses"]').click()
            expect(at("#addresses")).to_be_visible()
            at("#addresses [name=openai]").fill("https://example.org/v1")
            at("#addresses [type=submit]").click()
            at("#confirm [value=yes]").click()
            expect(at("#modal")).not_to_be_visible()
            expect(at("#openai-fields")).to_contain_text("https://example.org/v1")
            back()
            send("احسب 12 × 8")
            expect(at(".rich")).to_contain_text("96")
            shot("result")
            back()
            send("احسب 21 × 2 ثم احفظ النتيجة في result.txt")
            expect(at(".approval")).to_be_visible()
            expect(at(".payload")).to_contain_text("42")
            shot("approval")
            at('[data-allow="yes"]').click()
            expect(at(".rich")).to_contain_text("result.txt")
            print("PASS addresses, offline arithmetic and approval", flush=True)
            back()
            at("[data-do=attach]").click()
            expect(at(".attached")).to_contain_text("notes.txt")
            at(".send").click()
            expect(at(".rich").last).to_contain_text("6500")
            at(".reveal").click()
            at(".nav[data-page=files]").click()
            expect(at(".file-title")).to_contain_text("result.txt")
            at('[data-do="archive-files"]').click()
            at("#confirm [value=yes]").click()
            expect(at(".toast").last).to_contain_text("تم حفظ الملف")
            assert saved["workspace.zip"].startswith(b"PK")
            print("PASS attachments over 32 KiB, ZIP handoff and file workspace", flush=True)
            p.reload()
            expect(at("#prompt")).to_be_visible()
            assert not errors and not external, (errors, external)
            print("PASS reload, CSP, no UI network or page errors", flush=True)
        except Exception:
            print("Browser errors", errors, "External", external)
            shot("failure")
            raise
        finally:
            browser.close()
            engine.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apk", type=Path)
    parser.add_argument("--shots", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as d:
        exercise(Path(d), args.apk, args.shots)
