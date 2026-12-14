"""Same-origin FastAPI adapter and server-rendered static entry point."""

import asyncio
import json
import sqlite3
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import Field, SecretStr

from agent import FOUNDER, NAME, VERSION
from agent.agents.brain import Brain, public_run
from agent.core import Problem
from agent.core.config import Config
from agent.core.models import (
    UID,
    Archive,
    ChatInput,
    Decision,
    FileMove,
    FileSave,
    KeyInput,
    MemoryInput,
    ModelName,
    Preferences,
    Strict,
    TaskInput,
    TitleInput,
)
from agent.core.security import MAX_REQUEST, CredentialStore, Guard, check_text
from agent.providers import JsonHTTP
from agent.providers.directory import bundled
from agent.tools.project import project_zip

WEB = Path(__file__).with_name("web")


class Workspaces:
    def __init__(self, cfg: Config, http: JsonHTTP | None, credentials: CredentialStore | None = None):
        if cfg.demo and credentials is not None:
            raise ValueError("A preview cannot use a device credential store")
        self.credentials = credentials
        self.cfg = cfg
        self.http = http
        self.items: dict[str, Brain] = {}

    def get(self, session):
        if session not in self.items:
            if len(self.items) >= 64:
                raise Problem("too_many_sessions", 429)
            root = self.cfg.data_dir
            if self.cfg.demo:
                root = root / "preview" / session
            self.items[session] = Brain(self.cfg, root, self.http, credentials=self.credentials)
        return self.items[session]

    async def sweep(self):
        while True:
            await asyncio.sleep(60)
            for brain in self.items.values():
                brain.expire()


async def workspace(request: Request) -> Brain:
    return request.app.state.spaces.get(request.state.workspace)


async def confirmed(x_rem_confirm: Annotated[str | None, Header()] = None):
    # Explicit UI intent for direct user edits. Agent tool calls use challenges instead.
    if x_rem_confirm != "yes":
        raise Problem("confirm_required", 403)


Session = Annotated[Brain, Depends(workspace)]
confirm = [Depends(confirmed)]
router = APIRouter(prefix="/api")


@router.get("/state")
async def state(b: Session):
    b.expire()
    return {
        "name": NAME,
        "founder": FOUNDER,
        "version": VERSION,
        **b.metadata(),
        "conversations": b.store.conversations(),
        "tasks": b.store.tasks(),
    }


@router.put("/preferences", dependencies=confirm)
async def preferences(data: Preferences, b: Session):
    b.tools.validate(data)
    check_text(data.model_dump_json())
    if data.provider == "device":
        b.models.get(data).validate(data.device_model)
    if data.provider == "ollama":
        b.models.ollama.validate(data.ollama_model)
    if b.cfg.demo and data.provider == "openai" and not b.cfg.allow_keyless_openai:
        raise Problem("demo_restricted", 403)
    b.store.update_prefs(data)
    b.store.audit("preferences.update")
    return b.metadata()


@router.put("/credentials", dependencies=confirm)
async def key(data: KeyInput, b: Session):
    b.vault.update(data.key.get_secret_value())
    b.store.audit("credential.save")
    return {"key_source": b.vault.source()}


@router.delete("/credentials", dependencies=confirm)
async def forget_key(b: Session):
    b.vault.update(None)
    b.store.audit("credential.delete")
    return {"key_source": b.vault.source()}


@router.get("/providers/ollama")
async def models(b: Session):
    return {"models": await b.models.ollama.models()}


@router.get("/providers/directory")
async def directory(b: Session):
    # Local metadata only. No DNS, key, model request or third-party analytics.
    return bundled()


@router.post("/providers/discover", dependencies=confirm)
async def discover(b: Session, public: bool = False):
    try:
        data = await b.models.compatible.discover(public=public)
    except Problem:
        b.store.audit("model.discover", "failed")
        raise
    b.store.audit("model.discover")
    return data


@router.post("/providers/test", dependencies=confirm)
async def probe(data: Preferences, b: Session):
    try:
        result = await b.models.probe(data)
    except Problem:
        b.store.audit("provider.test", "failed")
        raise
    b.store.audit("provider.test")
    return result


@router.get("/conversations")
async def conversations(b: Session):
    b.expire()
    return b.store.conversations()


@router.get("/conversations/{cid}")
async def conversation(cid: UID, b: Session):
    b.expire()
    chat = b.store.chat(cid)
    chat["runs"] = [public_run(r) for r in chat["runs"]]
    return chat


@router.put("/conversations/{cid}", dependencies=confirm)
async def change_title(cid: UID, data: TitleInput, b: Session):
    b.store.rename_chat(cid, data.title)
    b.store.audit("chat.rename")
    return {"ok": True}


@router.delete("/conversations/{cid}", dependencies=confirm)
async def delete_chat(cid: UID, b: Session):
    b.store.delete_chat(cid)
    b.store.audit("chat.delete")
    return {"ok": True}


@router.post("/runs", status_code=202)
async def run(data: ChatInput, b: Session):
    return b.submit(data)


@router.get("/runs/{rid}")
async def status(rid: UID, b: Session):
    b.expire()
    run = b.store.run(rid)
    result = public_run(run)
    if rid in b.jobs:
        live = b.stream_text(rid)
        if live:
            result["stream_text"] = live
        if run.provider == "device":
            result["generated_tokens"] = b.models.adapters["device"].progress(b.jobs[rid])
    return result


@router.post("/runs/{rid}/decision")
async def decide(rid: UID, data: Decision, b: Session):
    return b.decide(rid, data)


@router.post("/runs/{rid}/cancel")
async def cancel(rid: UID, b: Session):
    return await b.cancel(rid)


@router.get("/memories")
async def memories(b: Session, q: Annotated[str, Query(max_length=200)] = ""):
    return b.memory.search(q)


@router.post("/memories", dependencies=confirm, status_code=201)
async def save_memory(data: MemoryInput, b: Session):
    item = b.store.save_memory(data)
    b.store.audit("memory.create")
    return item


@router.put("/memories/{mid}", dependencies=confirm)
async def update_memory(mid: UID, data: MemoryInput, b: Session):
    item = b.store.save_memory(data, mid)
    b.store.audit("memory.update")
    return item


@router.delete("/memories/{mid}", dependencies=confirm)
async def delete_memory(mid: UID, b: Session):
    b.store.delete_memory(mid)
    b.store.audit("memory.delete")
    return {"ok": True}


@router.get("/tasks")
async def tasks(b: Session):
    return b.store.tasks()


@router.post("/tasks", dependencies=confirm, status_code=201)
async def create_task(data: TaskInput, b: Session):
    task = b.store.save_task(data)
    b.store.audit("task.create")
    return task


@router.put("/tasks/{tid}", dependencies=confirm)
async def update_task(tid: UID, data: TaskInput, b: Session):
    task = b.store.save_task(data, tid)
    b.store.audit("task.update")
    return task


@router.delete("/tasks/{tid}", dependencies=confirm)
async def delete_task(tid: UID, b: Session):
    b.store.delete_task(tid)
    b.store.audit("task.delete")
    return {"ok": True}


@router.get("/files")
async def files(b: Session):
    return b.store.files()


@router.get("/files/archive", dependencies=confirm)
async def archive(b: Session):
    body = project_zip(b.store)
    b.store.audit("file.archive")
    return Response(
        content=body,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="workspace.zip"'},
    )


@router.get("/files/content")
async def open_file(b: Session, path: Annotated[str, Query(max_length=200)]):
    try:
        result = b.store.file(path)
    except ValueError as exc:
        raise Problem("bad_path", 422) from exc
    b.store.audit("file.read")
    return result


@router.put("/files/content", dependencies=confirm)
async def write_file(data: FileSave, b: Session):
    item = b.store.save_file(data)
    b.store.audit("file.save")
    return item


@router.post("/files/move", dependencies=confirm)
async def move_file(data: FileMove, b: Session):
    item = b.store.move_file(data)
    b.store.audit("file.move")
    return item


@router.delete("/files/content", dependencies=confirm)
async def delete_file(
    b: Session,
    path: Annotated[str, Query(max_length=200)],
    revision: Annotated[str, Query(pattern=r"^[a-f0-9]{64}$")],
):
    b.store.delete_file(path, revision)
    b.store.audit("file.delete")
    return {"ok": True}


@router.get("/audit")
async def audit(b: Session):
    return b.store.events()


class MultiKeyInput(Strict):
    provider: str = Field(min_length=2, max_length=32)
    key: SecretStr = Field(min_length=6, max_length=1024)
    label: str = Field(default="", max_length=60)


class MultiKeyUpdate(Strict):
    label: str | None = Field(default=None, max_length=60)
    key: SecretStr | None = Field(default=None, min_length=6, max_length=1024)
    active: bool | None = None


class CustomModelInput(Strict):
    provider: str = Field(min_length=2, max_length=32)
    model_id: ModelName
    name: str = Field(default="", max_length=80)
    capabilities: list[str] = Field(default_factory=lambda: ["chat"], max_length=6)
    free: bool = False


class ToggleModelInput(Strict):
    provider: str = Field(min_length=2, max_length=32)
    model_id: ModelName
    disabled: bool


def _custom_path(b: Brain) -> Path:
    return b.store.path.parent / "model_center.json"


def _load_center(b: Brain) -> dict:
    p = _custom_path(b)
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {"custom": data.get("custom", []), "disabled": data.get("disabled", [])}
        except Exception:
            pass
    return {"custom": [], "disabled": []}


def _save_center(b: Brain, data: dict):
    _custom_path(b).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


@router.get("/models/center")
async def model_center(b: Session):
    from agent.providers.registry import PROVIDERS

    prefs = b.store.prefs()
    state = _load_center(b)
    disabled = set(state["disabled"])
    providers_out = []
    for spec in PROVIDERS:
        models = [
            {
                "id": m.id,
                "name": m.name,
                "capabilities": list(m.capabilities),
                "free": m.free,
                "context": m.context,
                "custom": False,
                "disabled": f"{spec.id}:{m.id}" in disabled,
            }
            for m in spec.models
        ]
        for cm in state["custom"]:
            if cm.get("provider") == spec.id:
                models.append(
                    {
                        "id": cm["model_id"],
                        "name": cm.get("name") or cm["model_id"],
                        "capabilities": cm.get("capabilities") or ["chat"],
                        "free": bool(cm.get("free", False)),
                        "context": 32768,
                        "custom": True,
                        "disabled": f"{spec.id}:{cm['model_id']}" in disabled,
                    }
                )
        providers_out.append(
            {
                "id": spec.id,
                "name": spec.name,
                "protocol": spec.protocol,
                "endpoint": b.cfg.ollama_url if spec.id == "ollama" else (b.cfg.openai_base_url if spec.id == "openai" else spec.endpoint),
                "needs_key": spec.needs_key,
                "local": spec.local,
                "has_key": (not spec.needs_key) or b.keys.has_key(spec.id),
                "models": models,
            }
        )
    return {
        "active_provider": prefs.provider,
        "active_model": prefs.model,
        "fallback_provider": prefs.fallback_provider,
        "providers": providers_out,
    }


@router.post("/models/custom", dependencies=confirm)
async def add_custom_model(data: CustomModelInput, b: Session):
    from agent.providers.registry import PROVIDER_MAP

    if data.provider not in PROVIDER_MAP:
        raise Problem("not_found", 404)
    state = _load_center(b)
    state["custom"] = [
        x for x in state["custom"] if not (x.get("provider") == data.provider and x.get("model_id") == data.model_id)
    ]
    state["custom"].append(data.model_dump())
    _save_center(b, state)
    b.store.audit("model.custom_add")
    return {"ok": True}


@router.delete("/models/custom/{provider}/{model_id:path}", dependencies=confirm)
async def remove_custom_model(provider: str, model_id: str, b: Session):
    state = _load_center(b)
    state["custom"] = [
        x for x in state["custom"] if not (x.get("provider") == provider and x.get("model_id") == model_id)
    ]
    _save_center(b, state)
    b.store.audit("model.custom_delete")
    return {"ok": True}


@router.put("/models/toggle", dependencies=confirm)
async def toggle_model(data: ToggleModelInput, b: Session):
    state = _load_center(b)
    key = f"{data.provider}:{data.model_id}"
    disabled = set(state["disabled"])
    if data.disabled:
        disabled.add(key)
    else:
        disabled.discard(key)
    state["disabled"] = sorted(disabled)
    _save_center(b, state)
    return {"ok": True, "disabled": data.disabled}


@router.get("/keys")
async def list_keys(b: Session):
    return {"keys": b.keys.list()}


@router.post("/keys", dependencies=confirm)
async def create_key(data: MultiKeyInput, b: Session):
    from agent.providers.registry import PROVIDER_MAP

    if data.provider not in PROVIDER_MAP:
        raise Problem("not_found", 404)
    item = b.keys.add(data.provider, data.key.get_secret_value(), data.label)
    b.store.audit("credential.save")
    return item


@router.put("/keys/{key_id}", dependencies=confirm)
async def update_key(key_id: UID, data: MultiKeyUpdate, b: Session):
    item = b.keys.update(
        key_id,
        label=data.label,
        secret=data.key.get_secret_value() if data.key is not None else None,
        active=data.active,
    )
    b.store.audit("credential.save")
    return item


@router.delete("/keys/{key_id}", dependencies=confirm)
async def delete_key(key_id: UID, b: Session):
    b.keys.delete(key_id)
    b.store.audit("credential.delete")
    return {"ok": True}


@router.post("/keys/{key_id}/test", dependencies=confirm)
async def test_saved_key(key_id: UID, b: Session):
    provider, raw = b.keys.get_raw(key_id)
    res = await b.models.test_key(provider, raw)
    item = b.keys.set_status(key_id, res["status"])
    b.store.audit("provider.test", res["status"])
    return {**item, "latency_ms": res.get("latency_ms", 0), "error": res.get("error")}


class CouncilTarget(Strict):
    provider: str = Field(min_length=2, max_length=32)
    model: ModelName


class CouncilInput(Strict):
    prompt: str = Field(min_length=1, max_length=16000)
    targets: list[CouncilTarget] = Field(min_length=1, max_length=12)


@router.post("/council/ask")
async def council_ask(data: CouncilInput, b: Session):
    from agent.agents.council import ask_council

    check_text(data.prompt)
    report = await ask_council(b, data.prompt, [t.model_dump() for t in data.targets])
    b.store.audit("council.ask", f"{report['succeeded']}/{report['total']}")
    return report


@router.post("/diagnostics/run", dependencies=confirm)
async def run_ai_diagnostics(b: Session):
    from agent.providers.diagnostics import run_diagnostics

    report = await run_diagnostics(b)
    b.store.audit("diagnostics.run", f"{report['summary']['passed']}/{report['summary']['total']}")
    return report


@router.get("/export", dependencies=confirm)
async def export(b: Session):
    try:
        body = b.store.export().model_dump_json().encode()
    except ValueError as e:
        raise Problem("backup_large", 413) from e
    if len(body) > MAX_REQUEST:
        raise Problem("backup_large", 413)
    b.store.audit("data.export")
    return Response(
        content=body,
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="redouane-export.json"'},
    )


@router.post("/import", dependencies=confirm)
async def restore(data: Archive, b: Session):
    result = b.store.restore(data)
    b.store.audit("data.import")
    return result


def create_app(
    config: Config | None = None,
    *,
    http: JsonHTTP | None = None,
    serve_web: bool = True,
    credentials: CredentialStore | None = None,
) -> FastAPI:
    cfg = config or Config()
    if cfg.data_dir.resolve().is_relative_to(WEB.resolve()):
        raise ValueError("REM_DATA_DIR must not be inside the static web root")
    spaces = Workspaces(cfg, http, credentials)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        if not cfg.demo:
            spaces.get("owner")
        cleaner = asyncio.create_task(spaces.sweep())
        try:
            yield
        finally:
            cleaner.cancel()
            with suppress(asyncio.CancelledError):
                await cleaner
            for b in spaces.items.values():
                await b.shutdown()

    app = FastAPI(
        title=NAME, version=VERSION, docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan
    )
    app.state.spaces = spaces
    app.add_middleware(Guard, cfg=cfg)

    @app.exception_handler(Problem)
    async def problem(request, exc):
        return JSONResponse({"error": exc.code}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        # A validation error's normal response echoes parts of the input, possibly a key.
        return JSONResponse({"error": "invalid_input"}, status_code=422)

    @app.exception_handler(sqlite3.Error)
    async def storage_error(request, exc):
        return JSONResponse({"error": "storage_error"}, status_code=503)

    app.include_router(router)
    if serve_web:

        @app.api_route("/", methods=["GET", "HEAD"])
        @app.api_route("/index.html", methods=["GET", "HEAD"])
        async def home():
            return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})

        @app.get("/manifest.webmanifest")
        async def web_manifest():
            return FileResponse(
                WEB / "manifest.webmanifest",
                media_type="application/manifest+json",
                headers={"Cache-Control": "no-cache"},
            )

        @app.get("/sw.js")
        async def service_worker():
            return FileResponse(
                WEB / "sw.js",
                media_type="application/javascript",
                headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"},
            )

        app.mount("/static", StaticFiles(directory=WEB), name="static")
    return app
