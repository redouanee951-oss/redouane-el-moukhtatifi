import secrets
from pathlib import Path

import pytest
from conftest import CLIENT, CONFIRM, decide, local, reply, submit
from fastapi.testclient import TestClient
from pydantic import ValidationError

from agent.api import create_app
from agent.core.config import Config
from agent.core.security import MAX_REQUEST


def test_frontend_and_headers(client):
    index = client.get("/")
    assert index.status_code == 200 and "REDOUANE EL MOUKHTATIFI" in index.text
    assert "default-src 'self'" in index.headers["content-security-policy"]
    assert 'rel="manifest" href="/manifest.webmanifest"' in index.text
    assert 'rel="apple-touch-icon"' in index.text
    manifest = client.get("/manifest.webmanifest")
    assert manifest.status_code == 200
    assert manifest.headers["content-type"].startswith("application/manifest+json")
    assert manifest.json()["display"] == "standalone"
    worker = client.get("/sw.js")
    assert worker.status_code == 200
    assert worker.headers["service-worker-allowed"] == "/"
    assert "/api/" in worker.text
    assert client.get("/static/assets/apple-touch-icon.png").status_code == 200
    for path in ["app.js", "base.css", "assets/brand.svg", "assets/orb.webp", "assets/icons.svg"]:
        assert client.get("/static/" + path).status_code == 200
    assert client.get("/api/state").headers["cache-control"] == "no-store"
    assert client.get("/.env").status_code == 404


def test_auth_origin_and_header_limits(tmp_path):
    token = secrets.token_hex(24)
    with local(tmp_path, auth_token=token) as c:
        assert c.get("/api/state").status_code == 401
        assert c.get("/api/state", headers={"Authorization": "Bearer wrong"}).status_code == 401
        c.headers.update({"Authorization": "Bearer " + token})
        result = c.get("/api/state")
        assert result.status_code == 200 and token not in result.text
        for headers in [
            {"Origin": "https://unrelated.invalid"},
            {"Sec-Fetch-Site": "cross-site"},
            {"X-REM-Client": "0"},
        ]:
            assert c.get("/api/state", headers=headers).status_code == 403
        assert c.post("/api/runs", content=b"{}").status_code == 415
        assert (
            c.post(
                "/api/runs",
                content=b" " * (MAX_REQUEST + 1),
                headers={"Content-Type": "application/json"},
            ).status_code
            == 413
        )
        assert c.post("/api/tasks", json={"title": "oops"}).status_code == 403
        assert c.post("/api/runs", json={"message": "test", "auto_approve": True}).status_code == 422


def test_loopback_only_and_safe_bind(tmp_path):
    app = create_app(Config(_env_file=None, data_dir=tmp_path))
    with TestClient(app, client=("192.0.2.1", 5000), base_url="http://localhost", headers=CLIENT) as c:
        assert c.get("/api/state").status_code == 403
    with local(tmp_path) as c:
        assert c.get("/api/state", headers={"Host": "not-local.invalid"}).status_code == 403
    with pytest.raises(ValidationError):
        Config(_env_file=None, host="0.0.0.0")
    with pytest.raises(ValidationError):
        Config(_env_file=None, host="0.0.0.0", auth_token="short")


@pytest.mark.parametrize(
    "bad",
    [
        {"openai_base_url": "http://insecure.example/v1"},
        {"ollama_url": "file:///tmp/model"},
        {"openai_base_url": "https://test@example.org/v1"},
        {"openai_base_url": "https://example.org/v1?key=value"},
        {"public_apis": {"example": "http://localhost/api"}},
        {"demo": True, "enable_sandbox": True},
        {"demo": True, "openai_api_key": "not-a-real-secret"},
        {"demo": True, "allow_keyless_openai": True},
    ],
)
def test_untrusted_configuration(bad):
    with pytest.raises(ValidationError):
        Config(_env_file=None, **bad)


def test_sliding_window_rate_limit(tmp_path):
    with local(tmp_path, requests_per_minute=5) as c:
        for _ in range(5):
            assert c.get("/api/state").status_code == 200
        assert c.get("/api/state").status_code == 429


def test_demo_isolates_two_visitors(tmp_path):
    with local(tmp_path, demo=True) as c:
        assert c.get("/api/state").status_code == 401
        a = {"X-Rem-Session": secrets.token_hex(32)}
        b = {"X-Rem-Session": secrets.token_hex(32)}
        assert (
            c.post(
                "/api/memories", headers=a | CONFIRM, json={"title": "a", "content": "private"}
            ).status_code
            == 201
        )
        assert c.get("/api/memories", headers=b).json() == []
        assert c.get("/api/memories", headers=a).json()[0]["content"] == "private"
        assert (
            c.put("/api/credentials", headers=b | CONFIRM, json={"key": "random-value"}).status_code
            == 403
        )


def test_validation_errors_and_storage_never_return_key(tmp_path):
    key = secrets.token_urlsafe(32)
    with local(tmp_path) as c:
        invalid = c.put("/api/credentials", headers=CONFIRM, json={"key": key + "\nX: value"})
        assert invalid.status_code == 422 and key not in invalid.text
        assert c.put("/api/credentials", headers=CONFIRM, json={"key": key}).json() == {
            "key_source": "vault"
        }
        assert key.encode() not in (tmp_path / "credential.enc").read_bytes()
        assert c.app.state.spaces.get("owner").vault.read() == key
        for path in ("/api/state", "/api/audit", "/api/export"):
            assert key not in c.get(path, headers=CONFIRM).text
        assert all(key.encode() not in f.read_bytes() for f in Path(tmp_path).iterdir() if f.is_file())
    with local(tmp_path, openai_base_url="https://different.invalid/v1") as c:
        assert c.get("/api/state").json()["providers"]["key_source"] == "locked"
        assert c.delete("/api/credentials", headers=CONFIRM).json() == {"key_source": "none"}
    with local(tmp_path, openai_api_key=key) as c:
        assert c.delete("/api/credentials", headers=CONFIRM).status_code == 403
        assert c.get("/api/state").json()["providers"]["key_source"] == "environment"


def test_reject_probable_secrets_before_storage(client):
    token = "sk-" + secrets.token_hex(32)
    for endpoint, data in [
        ("runs", {"message": token}),
        ("files/content", {"path": "text.txt", "content": token}),
        ("memories", {"title": "bad", "content": token}),
    ]:
        res = client.request(
            "PUT" if endpoint == "files/content" else "POST",
            "/api/" + endpoint,
            headers=CONFIRM,
            json=data,
        )
        assert res.status_code == 422 and token not in res.text
    assert token not in client.get("/api/export", headers=CONFIRM).text


def test_memory_crud_search_and_persistence(tmp_path):
    with local(tmp_path) as c:
        body = {"kind": "fact", "title": "معلومات", "content": "مَدِينَةُ الرِّبَاط"}
        m = c.post("/api/memories", json=body, headers=CONFIRM).json()
        assert c.get("/api/memories", params={"q": "الرباط"}).json()[0]["id"] == m["id"]
        updated = c.put(
            "/api/memories/" + m["id"], json=body | {"content": "Électricité"}, headers=CONFIRM
        )
        assert updated.status_code == 200 and c.get("/api/memories?q=الرباط").json() == []
    with local(tmp_path) as c:
        assert c.get("/api/memories?q=electricite").json()[0]["id"] == m["id"]
        assert c.delete("/api/memories/" + m["id"], headers=CONFIRM).status_code == 200
        assert not c.get("/api/memories").json()
        assert c.delete("/api/memories/" + m["id"], headers=CONFIRM).status_code == 404


def test_task_link_and_conversation_lifecycle(client):
    task = client.post("/api/tasks", json={"title": "4+5", "priority": "high"}, headers=CONFIRM).json()
    r = submit(client, task["title"], task_id=task["id"])
    assert "9" in reply(client, r)
    linked = client.get("/api/tasks").json()[0]
    assert linked["conversation_id"] == r["conversation_id"] and linked["status"] == "doing"
    conversation = "/api/conversations/" + r["conversation_id"]
    assert client.put(conversation, json={"title": "Numbers"}, headers=CONFIRM).status_code == 200
    assert client.get("/api/conversations").json()[0]["title"] == "Numbers"
    assert client.delete(conversation, headers=CONFIRM).status_code == 200
    assert client.get("/api/runs/" + r["id"]).status_code == 404
    task_url = "/api/tasks/" + task["id"]
    assert client.get("/api/tasks").json()[0]["conversation_id"] is None
    assert (
        client.put(task_url, json={"title": "4+5", "status": "done"}, headers=CONFIRM).json()["status"]
        == "done"
    )
    assert client.delete(task_url, headers=CONFIRM).status_code == 200
    assert not client.get("/api/tasks").json()


def test_direct_file_optimistic_crud(client):
    path = "/api/files/content"
    data = {"path": "one.txt", "content": "one"}
    f = client.put(path, json=data, headers=CONFIRM).json()
    assert client.put(path, json=data, headers=CONFIRM).status_code == 409
    updated = client.put(
        path, json=data | {"content": "two", "revision": f["revision"]}, headers=CONFIRM
    ).json()
    assert updated["revision"] != f["revision"]
    args = {"path": "one.txt", "revision": updated["revision"], "destination": "two/two.txt"}
    assert client.post("/api/files/move", json=args, headers=CONFIRM).status_code == 200
    args = {"path": "two/two.txt", "revision": updated["revision"]}
    assert (
        client.delete(path, params=args | {"revision": f["revision"]}, headers=CONFIRM).status_code
        == 409
    )
    assert client.delete(path, params=args, headers=CONFIRM).status_code == 200
    assert client.get(path, params={"path": "../outside.txt"}).status_code == 422
    assert client.get("/api/files").json() == []


def test_portable_archive_merge_validates_before_write(tmp_path):
    with local(tmp_path / "source") as c:
        for cmd in ["/write a.txt\nhello", "/remember memo", "/task check"]:
            assert decide(c, submit(c, cmd))["status"] == "succeeded"
        export = c.get("/api/export", headers=CONFIRM).json()
        assert set(export) == {"version", "memories", "conversations", "tasks", "files"}
    with local(tmp_path / "dest") as c:
        bad = export | {"files": [{"path": "../escape.txt", "content": "no"}]}
        assert c.post("/api/import", headers=CONFIRM, json=bad).status_code == 422
        assert not c.get("/api/memories").json()
        stats = c.post("/api/import", headers=CONFIRM, json=export).json()
        assert stats == {"conversations": 3, "tasks": 1, "memories": 1, "files": 1, "skipped": 0}
        assert c.post("/api/import", headers=CONFIRM, json=export).json()["skipped"] == 3
        assert all(not chat["active_run"] for chat in c.get("/api/conversations").json())


def test_inspect_and_export_logical_project_only(client):
    import io
    import zipfile

    assert client.get("/api/files/archive", headers=CONFIRM).status_code == 404
    assert decide(client, submit(client, "/project counts"))["status"] == "succeeded"
    report = decide(client, submit(client, "/inspect counts"))
    assert "test_counts.py" in reply(client, report)
    assert client.get("/api/files/archive").status_code == 403
    res = client.get("/api/files/archive", headers=CONFIRM)
    with zipfile.ZipFile(io.BytesIO(res.content)) as archive:
        assert archive.testzip() is None
        assert sorted(archive.namelist()) == [
            "workspace/counts/README.md",
            "workspace/counts/counts.py",
            "workspace/counts/test_counts.py",
        ]


def test_database_cannot_be_served_as_static_content():
    from agent.api import WEB

    with pytest.raises(ValueError):
        create_app(Config(_env_file=None, data_dir=WEB / "test"))
