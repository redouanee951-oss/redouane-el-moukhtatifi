"""Request guards, log-safe errors and endpoint-bound local credential storage."""

import hashlib
import hmac
import json
import os
import re
import secrets
import time
from collections import deque
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

from . import Problem
from .config import Config, local_host

MAX_REQUEST = 52 * 1024 * 1024
# Reject common pasted credential shapes; this is not a general-purpose secret detector.
SECRET = re.compile(
    r"(?i)\b(?:sk-[A-Z0-9_-]{16,}|gh[pousr]_[a-z0-9]{20,}|"
    r"github_pat_[A-Z0-9_]{20,}|AKIA[A-Z0-9]{16}|bearer\s+[A-Z0-9_./+-]{16,})\b"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
)


def check_text(text: str):
    try:
        text.encode("utf-8")
    except UnicodeError as exc:
        raise Problem("invalid_text", 422) from exc
    if SECRET.search(text):
        raise Problem("secret_in_content", 422)
    if "\x00" in text:
        raise Problem("invalid_text", 422)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def new_id() -> str:
    return secrets.token_hex(16)


class CredentialStore(Protocol):
    """A platform may inject a device-bound store instead of desktop files."""

    def source(self) -> str: ...
    def read(self) -> str: ...
    def update(self, value: str | None) -> None: ...


class Vault:
    """The envelope key and the ciphertext never enter SQLite, exports or browser responses.

    File permissions protect against other OS users, not an attacker controlling this account.
    The configured environment is the preferred key source and is never overwritten via HTTP.
    """

    def __init__(self, cfg: Config, root: Path):
        self.cfg = cfg
        self.ciphertext = root / "credential.enc"
        self.master = root / "vault.key"
        self.endpoint = digest(cfg.openai_base_url)

    def source(self) -> str:
        if self.cfg.openai_api_key.get_secret_value():
            return "environment"
        if self.ciphertext.exists():
            try:
                self.read()
            except Problem:
                return "locked"
            return "vault"
        return "none"

    def read(self) -> str:
        env = self.cfg.openai_api_key.get_secret_value()
        if env or not self.ciphertext.exists():
            return env
        from cryptography.fernet import Fernet, InvalidToken

        try:
            payload = Fernet(self.master.read_bytes()).decrypt(self.ciphertext.read_bytes())
            saved = json.loads(payload)
            if saved["endpoint"] != self.endpoint:
                raise Problem("key_endpoint_changed", 409)
            return saved["key"]
        except (InvalidToken, ValueError, OSError, KeyError) as e:
            raise Problem("locked_key", 409) from e

    def update(self, value: str | None):
        if self.cfg.demo or self.cfg.openai_api_key.get_secret_value():
            raise Problem("key_managed", 403)
        if not value:
            self.ciphertext.unlink(missing_ok=True)
            return
        from cryptography.fernet import Fernet

        if not self.master.exists():
            with os.fdopen(os.open(self.master, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as f:
                f.write(Fernet.generate_key())
        temp = self.ciphertext.with_suffix("." + new_id())
        try:
            data = json.dumps({"key": value, "endpoint": self.endpoint}).encode()
            token = Fernet(self.master.read_bytes()).encrypt(data)
            with os.fdopen(os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as f:
                f.write(token)
            os.replace(temp, self.ciphertext)
        finally:
            temp.unlink(missing_ok=True)


class Limiter:
    def __init__(self):
        self.hits: dict[str, deque[float]] = {}

    def allow(self, bucket: str, limit: int):
        now = time.monotonic()
        if len(self.hits) > 2048:
            self.hits = {k: q for k, q in self.hits.items() if q and now - q[-1] < 60}
            if len(self.hits) > 2048 and bucket not in self.hits:
                return False
        q = self.hits.setdefault(bucket, deque())
        while q and now - q[0] >= 60:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True


class Guard:
    """Pure ASGI: validate the real peer, same-origin intent and actual bytes before parsing JSON."""

    def __init__(self, app, cfg: Config):
        self.app = app
        self.cfg = cfg
        self.limit = Limiter()

    def authorize(self, scope, headers: Headers) -> str:
        peer = (scope.get("client") or ("unknown",))[0]
        try:
            host = headers.get("host", "").lower()
            hostname = urlsplit("//" + host).hostname
            origin = headers.get("origin")
            if origin and urlsplit(origin).netloc.lower() != host:
                raise Problem("bad_origin", 403)
        except ValueError as e:
            raise Problem("bad_origin", 403) from e
        if headers.get("x-rem-client") != "1" or headers.get("sec-fetch-site") == "cross-site":
            raise Problem("bad_origin", 403)
        token = self.cfg.auth_token.get_secret_value()
        session = "owner"
        if token:
            expected = ("Bearer " + token).encode()
            if not hmac.compare_digest(headers.get("authorization", "").encode(), expected):
                if not self.limit.allow("auth:" + peer, 12):
                    raise Problem("rate_limit", 429)
                raise Problem("auth_required", 401)
        elif self.cfg.demo:
            client = headers.get("x-rem-session", "")
            if not re.fullmatch(r"[a-f0-9]{64}", client):
                raise Problem("missing_session", 401)
            session = digest(client)
        elif not (local_host(peer) and local_host(hostname)):
            raise Problem("local_only", 403)
        # Bound both total and model-heavy traffic. Polls count under the general limit only.
        if not self.limit.allow("all:" + peer, self.cfg.requests_per_minute):
            raise Problem("rate_limit", 429)
        if scope["method"] == "POST" and scope["path"] in ("/api/runs", "/api/providers/test", "/api/providers/discover"):
            if not self.limit.allow("jobs:" + peer, 20):
                raise Problem("rate_limit", 429)
        return session

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        is_api = scope["path"].startswith("/api/")

        async def safe_send(message):
            if message["type"] == "http.response.start":
                h = MutableHeaders(scope=message)
                policy = (
                    "default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; "
                    "style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'"
                )
                if not self.cfg.demo:
                    policy += "; frame-ancestors 'self'"
                h["Content-Security-Policy"] = policy
                h["X-Content-Type-Options"] = "nosniff"
                h["Referrer-Policy"] = "no-referrer"
                h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
                if is_api:
                    h["Cache-Control"] = "no-store"
            await send(message)

        if not is_api:
            return await self.app(scope, receive, safe_send)
        headers = Headers(scope=scope)
        try:
            scope.setdefault("state", {})["workspace"] = self.authorize(scope, headers)
            if scope["method"] in ("POST", "PUT", "PATCH"):
                if headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
                    raise Problem("json_required", 415)
            length = headers.get("content-length", "0")
            if not length.isdecimal() or len(length) > 10 or int(length) > MAX_REQUEST:
                raise Problem("body_too_large", 413)
            body = bytearray()
            while True:
                msg = await receive()
                if msg["type"] == "http.disconnect":
                    return
                body.extend(msg.get("body", b""))
                if len(body) > MAX_REQUEST:
                    raise Problem("body_too_large", 413)
                if not msg.get("more_body"):
                    break
        except Problem as exc:
            return await JSONResponse({"error": exc.code}, status_code=exc.status)(
                scope, receive, safe_send
            )
        sent = False

        async def replay():
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, safe_send)
