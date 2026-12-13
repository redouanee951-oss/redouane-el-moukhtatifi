"""Mandatory tests for the unified 18-provider AI Manager, API Keys Manager, Streaming, Fallback, and Diagnostics."""

import json

import httpx

from agent.core.config import Config
from agent.providers import JsonHTTP
from agent.providers.registry import PROVIDERS
from tests.conftest import CONFIRM, local


def make_client(tmp_path, handler):
    return local(tmp_path, handler)


def test_all_18_providers_and_model_center_crud(tmp_path):
    assert len(PROVIDERS) == 19

    def handler(req):
        return httpx.Response(200, json={"models": []})

    with make_client(tmp_path, handler) as c:
        center = c.get("/api/models/center").json()
        assert len(center["providers"]) == 19
        ids = {p["id"] for p in center["providers"]}
        for expected in (
            "pollinations",
            "ollama",
            "openai",
            "gemini",
            "anthropic",
            "deepseek",
            "mistral",
            "xai",
            "meta",
            "qwen",
            "cohere",
            "groq",
            "together",
            "openrouter",
            "huggingface",
            "perplexity",
            "cerebras",
            "sambanova",
            "fireworks",
        ):
            assert expected in ids

        assert (
            c.post(
                "/api/models/custom",
                json={"provider": "openai", "model_id": "gpt-4.1-nano", "name": "GPT-4.1 Nano", "free": False},
                headers=CONFIRM,
            ).status_code
            == 200
        )
        assert (
            c.put(
                "/api/models/toggle",
                json={"provider": "openai", "model_id": "gpt-4.1-nano", "disabled": True},
                headers=CONFIRM,
            ).status_code
            == 200
        )
        center2 = c.get("/api/models/center").json()
        openai_p = next(p for p in center2["providers"] if p["id"] == "openai")
        custom = next(m for m in openai_p["models"] if m["id"] == "gpt-4.1-nano")
        assert custom["custom"] is True and custom["disabled"] is True
        assert c.delete("/api/models/custom/openai/gpt-4.1-nano", headers=CONFIRM).status_code == 200


def test_multi_key_manager_masking_validation_and_no_leak(tmp_path):
    raw_secret = "sk-ant-super-secret-99887766"

    def handler(req):
        if req.url.host == "api.anthropic.com" and req.headers.get("x-api-key") == raw_secret:
            return httpx.Response(200, json={"content": [{"type": "text", "text": "OK"}]})
        return httpx.Response(401, json={"error": "invalid"})

    with make_client(tmp_path, handler) as c:
        k1 = c.post(
            "/api/keys",
            json={"provider": "anthropic", "label": "Primary Claude", "key": raw_secret},
            headers=CONFIRM,
        ).json()
        assert k1["provider"] == "anthropic"
        assert raw_secret not in json.dumps(k1)
        assert "••••" in k1["masked"]

        k2 = c.post(
            "/api/keys",
            json={"provider": "anthropic", "label": "Bad Key", "key": "sk-ant-wrong-111111"},
            headers=CONFIRM,
        ).json()
        assert len(c.get("/api/keys").json()["keys"]) == 2

        t_good = c.post(f"/api/keys/{k1['id']}/test", json={}, headers=CONFIRM).json()
        assert t_good["status"] == "valid"

        t_bad = c.post(f"/api/keys/{k2['id']}/test", json={}, headers=CONFIRM).json()
        assert t_bad["status"] == "invalid"

        # Verify raw secret never leaks in keys list or audit log
        blob = c.get("/api/keys").text + c.get("/api/audit").text
        assert raw_secret not in blob
        assert c.delete(f"/api/keys/{k2['id']}", headers=CONFIRM).status_code == 200


def test_native_protocols_streaming_and_fallback(tmp_path):
    seen = []

    def handler(req):
        seen.append((req.url.host, req.url.path, req.headers.get("x-api-key"), req.headers.get("authorization")))
        if req.url.host == "api.anthropic.com":
            sse = (
                'data: {"type":"content_block_delta","delta":{"text":"Hello "}}\n\n'
                'data: {"type":"content_block_delta","delta":{"text":"Claude"}}\n\n'
            )
            return httpx.Response(200, text=sse, headers={"content-type": "text/event-stream"})
        if req.url.host == "api.cohere.com":
            return httpx.Response(200, json={"message": {"content": [{"type": "text", "text": "Hello Cohere"}]}})
        if req.url.host == "api.groq.com":
            return httpx.Response(503, text="down")
        if req.url.path == "/api/chat":
            ndjson = (
                '{"message":{"content":"Fallback "},"done":false}\n'
                '{"message":{"content":"Works"},"done":true}\n'
            )
            return httpx.Response(200, text=ndjson)
        return httpx.Response(200, json={"models": [{"name": "qwen2.5:0.5b"}]})

    import asyncio

    from agent.agents.brain import Brain
    from agent.core.models import Preferences

    cfg = Config(data_dir=tmp_path, provider="ollama", ollama_model="qwen2.5:0.5b")
    brain = Brain(cfg, tmp_path, http=JsonHTTP(httpx.MockTransport(handler)))
    brain.keys.add("anthropic", "sk-ant-1234567890")
    brain.keys.add("cohere", "co-key-1234567890")
    brain.keys.add("groq", "gsk-key-1234567890")

    chunks = []
    ans_anth = asyncio.run(
        brain.models.generate(
            Preferences(provider="anthropic"),
            [{"role": "user", "content": "Hi"}],
            on_chunk=chunks.append,
        )
    )
    assert ans_anth == "Hello Claude" and chunks == ["Hello ", "Claude"]

    ans_cohere = asyncio.run(
        brain.models.generate(Preferences(provider="cohere"), [{"role": "user", "content": "Hi"}])
    )
    assert ans_cohere == "Hello Cohere"

    # Fallback from failing Groq to local Ollama
    ans_fb = asyncio.run(
        brain.models.generate(
            Preferences(provider="groq", fallback_provider="ollama"),
            [{"role": "user", "content": "Hi"}],
            on_chunk=lambda _: None,
        )
    )
    assert "Fallback Works" in ans_fb and "ollama" in ans_fb


def test_diagnostics_endpoint_runs_all_12_checks(tmp_path):
    def handler(req):
        if req.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen2.5:0.5b"}]})
        if req.url.path == "/api/chat":
            body = json.loads(req.content)
            if body.get("stream"):
                return httpx.Response(
                    200,
                    text='{"message":{"content":"1 2 "},"done":false}\n{"message":{"content":"3 4 5"},"done":true}\n',
                )
            text = "ATLAS" if "ATLAS" in json.dumps(body) else "OK"
            return httpx.Response(200, json={"message": {"content": text}})
        raise httpx.ConnectError("unreachable")

    with make_client(tmp_path, handler) as c:
        report = c.post("/api/diagnostics/run", json={}, headers=CONFIRM).json()
        assert report["summary"]["total"] == 12
        assert report["summary"]["failed"] == 0
        assert report["summary"]["passed"] >= 10


def test_independent_council_agent_and_image_attachment(tmp_path):
    from agent.core.models import FileInput

    img = FileInput(path="photo.png", content="data:image/png;base64,iVBORw0KGgo=")
    assert img.path == "photo.png"

    def handler(req):
        if req.url.path == "/api/chat":
            return httpx.Response(200, json={"message": {"content": "Answer from Ollama"}})
        if req.url.host == "text.pollinations.ai":
            return httpx.Response(
                200, json={"choices": [{"message": {"content": "Answer from Pollinations"}}]}
            )
        return httpx.Response(404)

    with make_client(tmp_path, handler) as c:
        res = c.post(
            "/api/council/ask",
            json={
                "prompt": "What is 2+2?",
                "targets": [
                    {"provider": "ollama", "model": "qwen2.5:0.5b"},
                    {"provider": "pollinations", "model": "openai-fast"},
                ],
            },
            headers=CONFIRM,
        ).json()
        assert res["total"] == 2 and res["succeeded"] == 2
        answers = {r["provider"]: r["answer"] for r in res["responses"]}
        assert answers["ollama"] == "Answer from Ollama"
        assert answers["pollinations"] == "Answer from Pollinations"


def test_large_photo_attachment_sends_real_vision_block_without_context_error(tmp_path):
    seen_payloads = []

    def handler(req):
        if req.url.host == "text.pollinations.ai":
            seen_payloads.append(json.loads(req.content))
            return httpx.Response(200, json={"choices": [{"message": {"content": "هذه صورة جميلة"}}]})
        return httpx.Response(404)

    big_b64 = "data:image/png;base64," + ("A" * 120_000)
    with make_client(tmp_path, handler) as c:
        c.put("/api/preferences", json={"provider": "pollinations"}, headers=CONFIRM)
        res = c.post(
            "/api/runs",
            json={
                "message": "صف هذه الصورة",
                "mode": "chat",
                "attachment": {"path": "sunset.png", "content": big_b64},
            },
        )
        assert res.status_code == 202
        rid = res.json()["id"]
        import time

        for _ in range(40):
            st = c.get(f"/api/runs/{rid}").json()
            if st["status"] in ("succeeded", "failed", "cancelled"):
                break
            time.sleep(0.05)
        assert st["status"] == "succeeded", st
        assert seen_payloads
        user_msg = seen_payloads[0]["messages"][-1]
        assert isinstance(user_msg["content"], list)
        assert user_msg["content"][1]["type"] == "image_url"
        assert user_msg["content"][1]["image_url"]["url"].startswith("data:image/png;base64,")
