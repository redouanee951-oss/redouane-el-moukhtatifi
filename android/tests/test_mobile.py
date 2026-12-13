"""Host tests of the actual Android in-process bridge, independent of an emulator."""

import json
import re
import time
import zipfile

import httpx
import pytest
from rem_mobile import MobileRuntime

from agent.core.security import MAX_REQUEST
from agent.providers import JsonHTTP


class MemoryKeys:
    """In-memory test double for the Android Keystore adapter. Never used by the APK."""

    stored = None

    def hasSecret(self):
        return self.stored is not None

    def readSecret(self, endpoint):
        if self.stored is None:
            return ""
        assert self.stored[0] == endpoint
        return self.stored[1]

    def storeSecret(self, endpoint, text):
        self.stored = (endpoint, text)

    def clearSecret(self):
        self.stored = None


class Client:
    def __init__(self, root):
        self.home = root / "db"
        self.out = root / "transfers"
        self.keys = MemoryKeys()
        self.visits = []
        self.launch()

    def launch(self):
        def model(request):
            self.visits.append(request)
            if request.url.path == "/api/chat":
                return httpx.Response(200, json={"message": {"content": "مرحبًا"}})
            assert request.headers["authorization"] == "Bearer integration-test-value"
            return httpx.Response(200, json={"choices": [{"message": {"content": "hola"}}]})

        self.runtime = MobileRuntime(
            self.home, self.out, self.keys, http=JsonHTTP(httpx.MockTransport(model))
        )

    def request(self, path, method="GET", body=None, confirmed=False, *, error=None):
        req = dict(path=path, method=method, body=body, confirmed=confirmed)
        result = json.loads(self.runtime.request(json.dumps(req, ensure_ascii=False)))
        if error:
            assert result == {"error": error}
            return None
        assert "result" in result, result
        return result["result"]

    def run(self, text, **extra):
        result = self.request("/runs", "POST", dict(message=text, **extra))
        return self.wait(result["id"])

    def wait(self, rid):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            run = self.request("/runs/" + rid)
            if run["status"] not in ("queued", "running"):
                return run
            time.sleep(0.03)
        raise AssertionError("Agent did not settle")

    def decide(self, run, approve=True):
        self.request(
            f"/runs/{run['id']}/decision", "POST", {"allow": approve, "challenge": run["challenge"]}
        )
        return self.wait(run["id"])

    def switch(self, provider):
        prefs = self.request("/state")["preferences"]
        self.request("/preferences", "PUT", {**prefs, "provider": provider}, True)


@pytest.fixture
def app(tmp_path):
    client = Client(tmp_path)
    try:
        yield client
    finally:
        client.runtime.close()


def test_cold_start_arabic_local_tools_and_no_code_execution(app):
    state = app.request("/state")
    assert state["preferences"]["provider"] == "offline"
    assert not state["demo"] and state["providers"]["key_source"] == "none"
    assert len(state["agents"]) == 8 and len(state["tools"]) == 22
    run = app.run("احسب 12 × 8")
    chat = app.request("/conversations/" + run["conversation_id"])
    assert "96" in chat["messages"][-1]["content"]
    assert app.run("/test print(1)")["error"] == "sandbox_unavailable"
    assert app.run("/check def f():\n    return 1")["status"] == "succeeded"
    assert app.run("Bonjour")["status"] == "succeeded"
    assert app.run("/chat I need a model")["error"] == "model_required"
    assert not app.visits


def test_approval_persistence_revisions_and_tickets(app):
    run = app.run("احسب 21 × 2 ثم احفظ النتيجة في result.txt")
    assert run["status"] == "waiting" and app.request("/files") == []
    assert app.decide(run)["status"] == "succeeded"
    app.request(
        f"/runs/{run['id']}/decision",
        "POST",
        {"allow": True, "challenge": run["challenge"]},
        error="stale_approval",
    )
    meta = app.request("/files/content?path=result.txt")
    assert "42" in meta["content"]
    app.request(
        "/files/content", "PUT", {"path": "result.txt", "content": "oops"}, True, error="file_conflict"
    )
    app.request("/memories", "POST", {"title": "اختبار", "content": "الرباط"}, True)
    app.request("/tasks", "POST", {"title": "جرب التطبيق"}, True)
    app.request("/export", error="confirm_required")
    t = app.request("/files/archive", confirmed=True)["ticket"]
    assert re.fullmatch("[a-f0-9]{32}\\.zip", t)
    with zipfile.ZipFile(app.out / t) as z:
        assert "42" in z.read("workspace/result.txt").decode()
    t = app.request("/export", confirmed=True)["ticket"]
    archive = json.loads((app.out / t).read_text())
    assert archive["version"] == 1 and len(archive["tasks"]) == 1
    assert "preferences" not in archive
    app.runtime.close()
    app.launch()
    assert not list(app.out.iterdir())
    assert app.request("/memories")[0]["content"] == "الرباط"
    assert app.request("/tasks")[0]["title"] == "جرب التطبيق"
    assert app.request("/files")[0]["path"] == "result.txt"
    result = app.request("/import", "POST", archive, True)
    assert result["skipped"] == 3


def test_key_bound_to_endpoint_cloud_and_ollama_both_require_approval(app):
    addresses = {"ollama": "http://127.0.0.1:11434", "openai": "https://example.org/v1"}
    app.request("/device/addresses", "PUT", addresses, True)
    app.request("/credentials", "PUT", {"key": "integration-test-value"}, True)
    app.switch("openai")
    assert app.keys.hasSecret()
    run = app.run("/chat hola")
    assert run["status"] == "waiting" and not app.visits
    assert app.decide(run)["status"] == "succeeded"
    assert str(app.visits[0].url) == "https://example.org/v1/chat/completions"
    app.request(
        "/device/addresses",
        "PUT",
        {**addresses, "openai": "https://example.net/v1"},
        True,
        error="remove_key_first",
    )
    assert "integration-test-value" not in json.dumps(app.request("/state"))
    txt = app.out / app.request("/export", confirmed=True)["ticket"]
    assert "integration-test-value" not in txt.read_text()
    app.request("/credentials", "DELETE", confirmed=True)
    assert app.keys.stored is None
    app.switch("ollama")
    run = app.run("/chat مرحبا")
    assert run["status"] == "waiting" and len(app.visits) == 1
    app.request("/device/addresses", "PUT", addresses, True, error="busy")
    assert app.decide(run)["status"] == "succeeded"
    assert str(app.visits[1].url) == "http://127.0.0.1:11434/api/chat"
    assert "authorization" not in app.visits[1].headers
    app.runtime.close()
    app.launch()
    assert app.request("/state")["providers"]["openai"] == addresses["openai"]
    assert app.decide(app.run("/chat hello"), False)["status"] == "cancelled"
    assert len(app.visits) == 2


@pytest.mark.parametrize(
    "path", ["//example.net/", "/state#origin", "/../state", "http://example.org", "/state\n"]
)
def test_bad_routes_are_never_fetched(app, path):
    app.request(path, error="invalid_input")
    assert not app.visits


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com",
        "https://user@host.example",
        "https://example.org?key=secret",
        "https://example.org:0",
        "https://example.org/../x",
        "https://example.org/%20",
        "http://127.0.0.1:11434",
        "https://example.org#fragment",
        "https://example.org:99999/model",
    ],
)
def test_unsafe_cloud_destinations_rejected(app, url):
    app.request("/device/addresses", "PUT", {"openai": url}, True, error="invalid_input")
    assert not app.visits


def test_request_limit_confirmations_and_import(app):
    app.request("/device/addresses", "PUT", {}, error="confirm_required")
    app.request("/preferences", "PUT", {}, error="confirm_required")
    app.request("/tasks", "POST", {"title": "مهمّة"}, 1, error="invalid_input")
    app.request("/runs", "POST", {"message": "x" * (MAX_REQUEST + 8192)}, error="body_too_large")
    app.request("/import", "POST", {"version": 1}, True, error="invalid_input")
    app.request(
        "/files/content", "PUT", {"path": "../a.txt", "content": "oops"}, True, error="invalid_input"
    )
    assert not app.request("/files")
    assert not app.visits


def test_device_library_catalog_and_download_guards(app):
    lib = app.request("/device/library")
    assert len(lib["items"]) == 32
    assert lib["active"] is None
    assert lib["space"] > 0
    app.request("/device/models/qwen25-05/download", "POST", {"activate": True}, error="confirm_required")
    app.request("/device/models/not-a-model/download", "POST", {"activate": True}, True, error="model_not_found")
    app.request("/device/models/qwen25-05/activate", "POST", {}, True, error="model_not_installed")
    directory = app.request("/providers/directory")
    assert len(directory["models"]) >= 100
    assert not app.visits


def test_downloader_verifies_checksum_and_blocks_bad_redirects(tmp_path):
    import httpx
    from rem_download import Downloads, _host

    assert _host(httpx.URL("https://huggingface.co/bartowski/Qwen2.5-0.5B-Instruct-GGUF/resolve/abc/x.gguf"))
    assert _host(httpx.URL("https://us.gcp.cdn.hf.co/some/blob"))
    for bad_url in ("http://huggingface.co/x.gguf", "https://evil.example.com/x.gguf"):
        assert not _host(httpx.URL(bad_url))

    dl = Downloads(tmp_path)
    spec = dl.find("smol2-135")
    bad = dl.path(spec)
    bad.parent.mkdir(parents=True, exist_ok=True)
    bad.write_bytes(b"corrupted-not-gguf")
    from agent.core import Problem

    with pytest.raises(Problem):
        dl.validate("smol2-135")
    dl.remove("smol2-135")
    assert not bad.exists()
