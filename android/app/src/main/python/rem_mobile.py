"""Private, in-process Android transport for the same FastAPI app and agent.

Nothing listens on the phone. httpx uses ASGITransport, never an HTTP socket, for
UI calls. Network model and source requests still go through the normal policy.
"""

import asyncio
import json
import re
import threading
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from pydantic import Field, StrictBool, field_validator
from rem_download import Downloads
from rem_infer import PhoneModel

from agent.api import Session, confirm, create_app
from agent.core import Problem
from agent.core.config import Config, check_url
from agent.core.models import Strict
from agent.core.security import MAX_REQUEST, check_text, new_id
from agent.providers import JsonHTTP, ModelHub


class Packet(Strict):
    method: str = Field(pattern=r"^(GET|PUT|POST|DELETE)$")
    path: str = Field(max_length=4096, pattern=r"^/[a-z0-9-]+(/[a-z0-9-]+)*(\?[^#\s]*)?$")
    body: dict | None = None
    confirmed: StrictBool = False


class Transfer(Strict):
    activate: StrictBool = False


class Addresses(Strict):
    ollama: str = Field(default="http://127.0.0.1:11434", max_length=240)
    openai: str = Field(default="https://api.openai.com/v1", max_length=240)

    @field_validator("ollama", "openai")
    @classmethod
    def approved_origin(cls, url, info):
        url = check_url(url.strip())
        if info.field_name == "ollama" and url == "http://127.0.0.1:11434":
            return url
        # No credentials, fragments, encoded paths or transport downgrade.
        parts = urlsplit(url)
        if (
            not re.fullmatch(r"https://[a-zA-Z0-9.-]+(?::[0-9]{1,5})?(?:/[A-Za-z0-9_.-]+)*", url)
            or ".." in url
            or "/./" in url
            or url.endswith("/.")
            or not parts.hostname
            or parts.hostname.startswith(".")
            or parts.hostname.endswith(".")
        ):
            raise ValueError("Invalid endpoint")
        return url


class AndroidVault:
    """Java holds the non-exportable Android Keystore wrapping key, not Python."""

    def __init__(self, device, addresses):
        self.device = device
        self.addresses = addresses

    def source(self):
        try:
            return "vault" if self.device.hasSecret() else "none"
        except Exception:
            return "locked"

    def read(self):
        try:
            return str(self.device.readSecret(self.addresses.openai))
        except Exception:
            raise Problem("locked_key", 409) from None

    def update(self, value):
        try:
            if value:
                self.device.storeSecret(self.addresses.openai, value)
            else:
                self.device.clearSecret()
        except Exception:
            raise Problem("locked_key", 409) from None


def mobile_api(root: Path, device, http=None):
    config_path = root / "providers.json"
    endpoints = (
        Addresses.model_validate_json(config_path.read_bytes()) if config_path.exists() else Addresses()
    )
    vault = AndroidVault(device, endpoints)
    cfg = Config(
        _env_file=None,
        provider="offline",
        host="127.0.0.1",
        data_dir=root,
        enable_sandbox=False,
        demo=False,
        auth_token="",
        openai_api_key="",
        ollama_url=endpoints.ollama,
        openai_base_url=endpoints.openai,
        allow_keyless_openai=False,
    )
    network = http or JsonHTTP()
    app = create_app(cfg, http=network, credentials=vault, serve_web=False)
    # Other Android apps can also use localhost. Review ANY model payload, even to Ollama.
    owner = app.state.spaces.get("owner")
    owner.models.ollama.confirm = True
    library = Downloads(root, device=device)
    phone = PhoneModel(library, device)
    owner.models.adapters["device"] = phone
    owner.models.compatible.confirm = False
    app.state.downloads = library

    def active(b):
        prefs = b.store.prefs()
        return prefs.device_model if prefs.provider == "device" else None

    def select(b, key):
        phone.validate(key)
        prefs = b.store.prefs().model_copy(update={"provider":"device", "device_model":key})
        b.store.update_prefs(prefs)
        b.store.audit("preferences.update")

    @app.get("/api/device/library")
    async def catalog(b: Session):
        return {"items":library.rows(),"space":library.space(),"ram":phone.capacity(),
                "transfer":library.state, "active":active(b)}

    @app.get("/api/device/transfer")
    async def transfer(b: Session):
        return {"transfer":library.state,"active":active(b)}

    @app.post("/api/device/models/{key}/download", dependencies=confirm)
    async def download(key:str, data:Transfer, b:Session):
        original = b.store.prefs()
        def finish(item):
            b.store.audit("model.installed")
            # Installation never overrides a provider chosen while downloading.
            now = b.store.prefs()
            if (data.activate and original.provider == now.provider and original.model == now.model
                and not b.jobs and not b.store.waiting()):
                select(b, item.id)
                return True
            return False
        state = library.start(key, finish)
        b.store.audit("model.download")
        return state

    @app.post("/api/device/models/{key}/pause", dependencies=confirm)
    async def pause(key:str, b:Session):
        library.find(key)
        state = await library.pause(key)
        b.store.audit("model.pause")
        return {"transfer":state}

    @app.post("/api/device/models/{key}/activate", dependencies=confirm)
    async def activate(key:str, b:Session):
        if b.jobs or b.store.waiting():
            raise Problem("busy", 409)
        select(b, key)
        return b.metadata()

    @app.delete("/api/device/models/{key}", dependencies=confirm)
    async def delete(key:str, b:Session):
        if b.jobs or b.store.waiting() or phone.active or phone.lock.locked():
            raise Problem("busy",409)
        library.remove(key)
        if active(b) == key:
            b.store.update_prefs(b.store.prefs().model_copy(update={"provider":"offline"}))
        b.store.audit("model.delete")
        return b.metadata()

    @app.put("/api/device/addresses", dependencies=confirm)
    async def addresses(data: Addresses, b: Session):
        check_text(data.model_dump_json())
        if b.jobs or b.store.waiting():
            raise Problem("busy", 409)
        if data.openai != vault.addresses.openai and vault.source() != "none":
            raise Problem("remove_key_first", 409)
        tmp = config_path.with_suffix(".new")
        try:
            tmp.write_text(data.model_dump_json(), encoding="utf8")
            tmp.replace(config_path)
        except OSError:
            raise Problem("storage_error", 503) from None
        vault.addresses = data
        cfg.ollama_url = data.ollama
        cfg.openai_base_url = data.openai
        b.models = ModelHub(cfg, vault, network)
        b.models.adapters["device"] = phone
        b.models.ollama.confirm = True
        b.store.audit("preferences.update")
        return b.metadata()

    return app


def failure(code):
    return json.dumps({"error": code})


class MobileRuntime:
    """One process, one workspace and a persistent asyncio loop for jobs and approvals."""

    def __init__(self, private_path, transfer_path, device, *, http=None):
        self.root = Path(private_path)
        self.transfer = Path(transfer_path)
        self.transfer.mkdir(exist_ok=True, parents=True, mode=0o700)
        # Remove unused handoffs from a previous process; never follow supplied paths.
        for item in self.transfer.iterdir():
            if re.fullmatch(r"[a-f0-9]{32}\.(?:zip|json)", item.name):
                item.unlink(missing_ok=True)
        self.loop = asyncio.new_event_loop()
        self.worker = threading.Thread(target=self._serve, name="rem-loop", daemon=True)
        self.worker.start()
        try:
            self._run(self._start(device, http))
        except Exception:
            self._stop()
            raise

    def _serve(self):
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def _run(self, coro):
        result = asyncio.run_coroutine_threadsafe(coro, self.loop)
        try:
            return result.result(timeout=130)
        except TimeoutError:
            result.cancel()
            raise

    async def _start(self, device, http):
        self.app = mobile_api(self.root, device, http)
        self.life = self.app.router.lifespan_context(self.app)
        await self.life.__aenter__()
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(
                app=self.app, client=("127.0.0.1", 0), raise_app_exceptions=False
            ),
            base_url="http://127.0.0.1",
            trust_env=False,
            follow_redirects=False,
            headers={"x-rem-client": "1", "origin": "http://127.0.0.1"},
        )

    def request(self, payload):
        try:
            if len(payload.encode("utf-8")) > MAX_REQUEST + 8192:
                return failure("body_too_large")
            packet = Packet.model_validate_json(payload)
            return self._run(self._dispatch(packet))
        except (ValueError, UnicodeError):
            return failure("invalid_input")
        except TimeoutError:
            return failure("model_timeout")
        except Exception:
            return failure("internal_error")

    async def _dispatch(self, packet):
        change = packet.method in {"POST", "PUT"}
        if not change and packet.body is not None:
            return failure("invalid_input")
        headers = {"x-rem-confirm": "yes"} if packet.confirmed else {}
        result = await self.client.request(
            packet.method,
            "/api" + packet.path,
            headers=headers,
            json=(packet.body or {}) if change else None,
        )
        if not result.is_success:
            try:
                return failure(result.json().get("error", "internal_error"))
            except (ValueError, AttributeError):
                return failure("internal_error")
        if packet.path.split("?")[0] in {"/files/archive", "/export"}:
            # Avoid a multi-megabyte round trip across WebView. Native code accepts
            # only a random one-use ticket for a private file in this directory.
            suffix = ".zip" if result.headers.get("content-type") == "application/zip" else ".json"
            ticket = new_id() + suffix
            try:
                for old in self.transfer.iterdir():
                    if re.fullmatch(r"[a-f0-9]{32}" + re.escape(suffix), old.name):
                        old.unlink(missing_ok=True)
                with (self.transfer / ticket).open("xb") as out:
                    out.write(result.content)
            except OSError:
                return failure("storage_error")
            return json.dumps({"result": {"ticket": ticket}})
        if result.headers.get("content-type", "").split(";")[0] != "application/json":
            return failure("internal_error")
        return '{"result":' + result.content.decode("utf-8") + "}"

    async def _shutdown(self):
        await self.app.state.downloads.pause()
        await self.client.aclose()
        await self.life.__aexit__(None, None, None)
        await self.loop.shutdown_asyncgens()
        await self.loop.shutdown_default_executor()

    def _stop(self):
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.worker.join(timeout=5)
        if not self.worker.is_alive():
            self.loop.close()

    def close(self):
        try:
            self._run(self._shutdown())
        finally:
            self._stop()
