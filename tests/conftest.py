"""Use fresh SQLite databases. No private credentials or internet access in the default suite."""

import os
import time
from contextlib import contextmanager

import httpx
import pytest
from fastapi.testclient import TestClient

from agent.api import create_app
from agent.core.config import Config
from agent.providers import JsonHTTP

CLIENT = {"X-REM-Client": "1"}
CONFIRM = {"X-REM-Confirm": "yes"}


@pytest.fixture(autouse=True)
def clean_config(monkeypatch):
    for name in os.environ:
        if name.startswith("REM_"):
            monkeypatch.delenv(name)


def no_network(request):
    raise AssertionError("Unexpected external HTTP request")


@contextmanager
def local(tmp_path, handler=no_network, **kwargs):
    cfg = Config(_env_file=None, data_dir=tmp_path, **kwargs)
    app = create_app(cfg, http=JsonHTTP(transport=httpx.MockTransport(handler)))
    with TestClient(app, client=("127.0.0.1", 31500), base_url="http://127.0.0.1", headers=CLIENT) as c:
        yield c


@pytest.fixture
def client(tmp_path):
    with local(tmp_path, provider="offline") as c:
        yield c


def wait(c, rid, until=("waiting", "succeeded", "cancelled", "failed"), seconds=5):
    start = time.monotonic()
    while time.monotonic() - start < seconds:
        res = c.get("/api/runs/" + rid)
        assert res.status_code == 200, res.text
        data = res.json()
        if data["status"] in until:
            return data
        time.sleep(0.045)
    raise AssertionError("Run did not reach a stable state")


def submit(c, text, **kwargs):
    res = c.post("/api/runs", json={"message": text, **kwargs})
    assert res.status_code == 202, res.text
    return wait(c, res.json()["id"])


def decide(c, r, allow=True):
    assert r["status"] == "waiting", r
    res = c.post(f"/api/runs/{r['id']}/decision", json={"challenge": r["challenge"], "allow": allow})
    assert res.status_code == 200, res.text
    return wait(c, r["id"])


def reply(c, r):
    chat = c.get("/api/conversations/" + r["conversation_id"]).json()
    assert chat["messages"][-1]["role"] == "assistant"
    return chat["messages"][-1]["content"]


def prefs(c, **overrides):
    data = c.get("/api/state").json()["preferences"] | overrides
    res = c.put("/api/preferences", json=data, headers=CONFIRM)
    assert res.status_code == 200, res.text
    return res.json()["preferences"]
