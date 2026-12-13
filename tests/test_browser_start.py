"""Exercise the actual socket and OS-browser handoff without opening a desktop in CI."""

import threading

import httpx
import uvicorn

from agent.__main__ import LocalBrowserServer
from agent.api import create_app
from agent.core.config import Config


def test_home_alias_and_browser_readiness(client):
    page = client.get("/")
    for route in ("/", "/index.html"):
        headers = client.head(route)
        assert headers.status_code == 200 and headers.content == b""
        assert int(headers.headers["content-length"]) == len(page.content)
        assert client.get(route).content == page.content
    assert "START-WINDOWS.cmd" in page.text


def test_open_tab_happens_after_listening(tmp_path, monkeypatch):
    observed = []
    opened = threading.Event()

    def open_browser(url):
        try:
            res = httpx.get(url, timeout=5, trust_env=False)
            observed.append((url, res.status_code, "REDOUANE EL MOUKHTATIFI" in res.text))
            return True
        finally:
            opened.set()

    monkeypatch.setattr("agent.__main__.webbrowser.open_new_tab", open_browser)
    app = create_app(Config(_env_file=None, provider="offline", data_dir=tmp_path))
    server = LocalBrowserServer(
        uvicorn.Config(app, host="127.0.0.1", port=0, proxy_headers=False, log_level="error")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        assert opened.wait(10)
        assert len(observed) == 1
        url, status, ok = observed[0]
        assert url.startswith("http://127.0.0.1:") and status == 200 and ok
    finally:
        server.should_exit = True
        thread.join(timeout=8)
    assert not thread.is_alive()
