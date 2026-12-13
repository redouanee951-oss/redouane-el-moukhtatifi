"""Deterministic contract tests. Real network smoke checks are in scripts/check_connections.py."""

import asyncio
import json
import secrets

import httpx
import pytest
from conftest import CONFIRM, decide, local, prefs, reply, submit, wait

from agent import NAME


def test_local_chat_contract_history_and_recall(tmp_path):
    calls = []

    def serve(req):
        assert req.url.path == "/api/chat" and "authorization" not in req.headers
        body = json.loads(req.content)
        calls.append(body)
        return httpx.Response(200, json={"message": {"content": "Local answer"}})

    with local(tmp_path, serve) as c:
        c.post(
            "/api/memories",
            headers=CONFIRM,
            json={"title": "format", "kind": "preference", "content": "use bullet points"},
        )
        first = submit(c, "What is SQLite?")
        second = submit(c, "What is a row?", conversation_id=first["conversation_id"])
        assert reply(c, second) == "Local answer"
        assert calls[1]["stream"] is False and NAME in calls[1]["messages"][0]["content"]
        assert "use bullet points" in calls[1]["messages"][1]["content"]
        assert [m["content"] for m in calls[1]["messages"][-3:]] == [
            "What is SQLite?",
            "Local answer",
            "What is a row?",
        ]
        prefs(c, recall_memory=False)
        submit(c, "Bonjour, donne une idée.")
        assert (
            "use bullet points" not in json.dumps(calls[2])
            and "French" in calls[2]["messages"][0]["content"]
        )


def test_compatible_api_explicit_approval_and_auth(tmp_path):
    key = secrets.token_hex(25)
    calls = []

    def serve(req):
        calls.append(req)
        assert str(req.url) == "https://provider.invalid/v1/chat/completions"
        assert req.headers["authorization"] == "Bearer " + key
        return httpx.Response(200, json={"choices": [{"message": {"content": "Compatible answer"}}]})

    with local(
        tmp_path,
        serve,
        provider="openai",
        openai_model="demo",
        openai_api_key=key,
        openai_base_url="https://provider.invalid/v1",
    ) as c:
        r = submit(c, "Tell me about rivers.")
        assert not calls and r["preview"]["risk"] == "model"
        assert key not in json.dumps(r)
        assert r["preview"]["args"]["messages"][-1]["content"] == "Tell me about rivers."
        result = decide(c, r)
        assert len(calls) == 1 and reply(c, result) == "Compatible answer"
        assert json.loads(calls[0].content)["messages"] == r["preview"]["args"]["messages"]
        assert json.loads(calls[0].content)["model"] == "demo"
        denied = decide(c, submit(c, "Another question"), False)
        assert denied["status"] == "cancelled" and len(calls) == 1


def test_model_context_recheck_after_memory_edit(tmp_path):
    with local(tmp_path, provider="openai", openai_api_key=secrets.token_urlsafe(20)) as c:
        request = submit(c, "Explain integration.")
        c.post(
            "/api/memories",
            headers=CONFIRM,
            json={"kind": "preference", "title": "format", "content": "short"},
        )
        assert decide(c, request)["error"] == "approval_changed"


def test_list_filter_probe_and_fail_closed_without_key(tmp_path):
    def serve(req):
        if req.url.path == "/api/tags":
            return httpx.Response(
                200, json={"models": [{"name": "small:1b"}, {"name": "bad-cloud"}, {"name": "a\n"}]}
            )
        if req.url.path == "/api/chat":
            assert json.loads(req.content)["options"]["num_predict"] == 16
            return httpx.Response(200, json={"message": {"content": "OK"}})
        raise AssertionError(req.url)

    with local(tmp_path, serve) as c:
        models = c.get("/api/providers/ollama").json()["models"]
        assert models == ["small:1b"]
        data = prefs(c, ollama_model=models[0])
        resp = c.post("/api/providers/test", json=data, headers=CONFIRM)
        assert resp.json()["ok"]
        prefs(c, provider="openai")
        assert submit(c, "What is AI?")["error"] == "key_required"


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (401, "model_auth"),
        (404, "model_not_found"),
        (429, "model_rate"),
        (502, "model_error"),
        (307, "model_error"),
        (200, "model_invalid"),
    ],
)
def test_vendor_failure_is_sanitized_and_does_not_switch(tmp_path, status, expected):
    calls = []

    def serve(req):
        calls.append(req)
        return httpx.Response(
            status, text="sensitive debug information", headers={"Location": "https://other.invalid/"}
        )

    with local(tmp_path, serve) as c:
        r = submit(c, "Tell me about trees.")
        assert r["error"] == expected and len(calls) == 1
        assert "sensitive debug information" not in json.dumps(r) + c.get("/api/audit").text


def test_planned_calls_have_no_extra_authority(tmp_path):
    proposed = {
        "steps": [
            {"tool": "calculate", "text": "8*7"},
            {"tool": "write_file", "target": "answer.md", "previous": True},
        ]
    }

    def serve(req):
        assert json.loads(req.content)["format"] == "json"
        return httpx.Response(200, json={"message": {"content": json.dumps(proposed)}})

    with local(tmp_path, serve) as c:
        run = submit(c, "Calculate 8*7 then save the result.", mode="delegate")
        assert run["cursor"] == 2 and run["status"] == "waiting" and not c.get("/api/files").json()
        assert "56" in run["preview"]["args"]["content"]
        assert decide(c, run)["status"] == "succeeded"
        proposed["steps"] = [{"tool": "test_code", "text": "print(42)"}]
        assert submit(c, "/agent Run code")["error"] == "invalid_plan"
        proposed["steps"] = [{"tool": "write_file", "target": "x.txt", "text": "text", "approved": True}]
        assert submit(c, "/agent write a file")["error"] == "invalid_plan"


def test_model_text_is_not_an_action(tmp_path):
    with local(
        tmp_path,
        lambda r: httpx.Response(200, json={"message": {"content": "/write yes.txt\nnot authorized"}}),
    ) as c:
        result = submit(c, "Discuss permissions.")
        assert reply(c, result).startswith("/write") and not c.get("/api/files").json()


def test_cancel_inflight_job(tmp_path):
    async def slow(req):
        await asyncio.sleep(15)
        return httpx.Response(200, json={"message": {"content": "late"}})

    with local(tmp_path, slow) as c:
        r = c.post("/api/runs", json={"message": "Draft a report"}).json()
        wait(c, r["id"], until=("running",))
        res = c.post("/api/runs/" + r["id"] + "/cancel", json={})
        assert res.json()["status"] == "cancelled"
        assert len(c.get("/api/conversations/" + r["conversation_id"]).json()["messages"]) == 1


def test_wiki_ranking_safe_links_and_get_aliases(tmp_path):
    calls = []

    def handler(req):
        calls.append(req)
        if req.url.host == "ar.wikipedia.org":
            assert req.url.params["srsearch"] == "الرباط"
            docs = [
                {"pageid": 12, "title": "الرباط", "snippet": "<b>الرباط</b> عاصمة المغرب."},
                {"pageid": 12, "title": "حذف المكرر"},
                {"pageid": "ignore", "title": "invalid"},
            ]
            return httpx.Response(200, json={"query": {"search": docs}})
        assert req.url.host == "api.github.com" and not req.url.query
        return httpx.Response(200, json={"value": 123})

    with local(tmp_path, handler) as c:
        result = submit(c, "ابحث عن الرباط")
        assert not calls and result["preview"]["args"]["query"] == "الرباط"
        answer = reply(c, decide(c, result))
        assert answer.count("https://ar.wikipedia.org/?curid=12") == 1 and "<b>" not in answer
        assert submit(c, "/api https://other.invalid/")["error"] == "unknown_api"
        assert "123" in reply(c, decide(c, submit(c, "/api fastapi")))
        assert len(calls) == 2


def test_response_bound_and_connect_failure(tmp_path):
    def handler(req):
        if req.url.path == "/api/chat":
            raise httpx.ConnectError("private details")
        return httpx.Response(200, content=b"X" * 129000)

    with local(tmp_path, handler) as c:
        assert submit(c, "Can you answer?")["error"] == "model_unavailable"
        assert decide(c, submit(c, "/api fastapi"))["error"] == "source_large"


def test_proposed_arithmetic_is_recomputed_not_trusted(tmp_path):
    proposed = {"steps": [{"tool": "calculate", "text": "3 * 6 = 1999"}]}
    with local(
        tmp_path, lambda r: httpx.Response(200, json={"message": {"content": json.dumps(proposed)}})
    ) as c:
        result = submit(c, "Calculate 3 times 6", mode="delegate")
        assert "18" in reply(c, result) and "1999" not in reply(c, result)


def test_directory_and_discovery_require_confirmation_and_filter(tmp_path):
    from agent.providers.directory import ROUTER, clean_models

    raw = {
        "data": [
            {
                "id": "qwen/qwen3-8b:free",
                "context_length": 32768,
                "architecture": {"input_modalities": ["text"], "output_modalities": ["text"]},
            },
            {
                "id": "vendor/image-gen",
                "architecture": {"input_modalities": ["text"], "output_modalities": ["image"]},
            },
            {"id": "vendor/batch-job", "supported_parameters": ["batch"]},
        ]
    }
    cleaned = clean_models(raw, router=True)
    assert cleaned == [("qwen/qwen3-8b:free", 32768, "")]

    def serve(req):
        if str(req.url) == ROUTER + "/models":
            return httpx.Response(200, json=raw)
        if req.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "local-chat-7b", "context_length": 8192}]})
        return httpx.Response(404)

    with local(tmp_path, serve) as c:
        d = c.get("/api/providers/directory").json()
        assert d["endpoint"] == ROUTER and len(d["models"]) >= 100
        assert c.post("/api/providers/discover", json={}).status_code == 403
        pub = c.post("/api/providers/discover?public=true", json={}, headers=CONFIRM).json()
        assert pub["models"] == [["qwen/qwen3-8b:free", 32768, ""]]
        srv = c.post("/api/providers/discover", json={}, headers=CONFIRM).json()
        assert srv == {"error": "key_required"}
        assert c.put("/api/credentials", json={"key": "sk-test-12345"}, headers=CONFIRM).status_code == 200
        srv = c.post("/api/providers/discover", json={}, headers=CONFIRM).json()
        assert srv["models"] == [["local-chat-7b", 8192, ""]]
