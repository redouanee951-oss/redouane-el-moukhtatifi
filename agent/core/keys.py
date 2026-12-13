"""Multi-provider, multi-key API Key Manager. Never exposes raw keys after saving."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from agent.core import Problem
from agent.core.security import new_id


def mask_key(raw: str) -> str:
    raw = raw.strip()
    if len(raw) <= 8:
        return "••••" + raw[-2:] if len(raw) >= 2 else "••••"
    return f"{raw[:4]}••••{raw[-4:]}"


class KeyManager:
    """Stores multiple API keys per provider securely on disk (encrypted when Fernet is available)."""

    def __init__(self, root: Path, legacy_vault=None):
        self.root = root
        self.legacy = legacy_vault
        self.path = root / "api_keys.dat"
        self.secret_path = root / ".api_keys.master"
        self._fernet = self._init_fernet()

    def _init_fernet(self):
        try:
            from cryptography.fernet import Fernet
        except ImportError:
            return None
        if not self.secret_path.exists():
            self.root.mkdir(parents=True, exist_ok=True)
            key = Fernet.generate_key()
            fd = os.open(self.secret_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(key)
        return Fernet(self.secret_path.read_bytes().strip())

    def _load(self) -> list[dict]:
        if not self.path.exists():
            return []
        raw = self.path.read_bytes()
        if not raw:
            return []
        if self._fernet is not None:
            try:
                raw = self._fernet.decrypt(raw)
            except Exception:
                return []
        try:
            data = json.loads(raw.decode("utf-8"))
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _save(self, items: list[dict]):
        self.root.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(items, ensure_ascii=False).encode("utf-8")
        if self._fernet is not None:
            payload = self._fernet.encrypt(payload)
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(payload)

    @staticmethod
    def _public(item: dict) -> dict:
        return {
            "id": item["id"],
            "provider": item["provider"],
            "label": item.get("label", ""),
            "masked": mask_key(item.get("secret", "")),
            "active": bool(item.get("active", False)),
            "status": item.get("status", "unverified"),
            "checked_at": item.get("checked_at"),
        }

    def list(self, provider: str | None = None) -> list[dict]:
        items = self._load()
        if provider:
            items = [x for x in items if x["provider"] == provider]
        return [self._public(x) for x in items]

    def add(self, provider: str, secret: str, label: str = "") -> dict:
        items = self._load()
        for x in items:
            if x["provider"] == provider:
                x["active"] = False
        entry = {
            "id": new_id(),
            "provider": provider,
            "label": (label or provider).strip()[:60],
            "secret": secret.strip(),
            "active": True,
            "status": "unverified",
            "checked_at": None,
        }
        items.append(entry)
        self._save(items)
        return self._public(entry)

    def update(self, key_id: str, *, label: str | None = None, secret: str | None = None, active: bool | None = None) -> dict:
        items = self._load()
        target = next((x for x in items if x["id"] == key_id), None)
        if not target:
            raise Problem("not_found", 404)
        if label is not None:
            target["label"] = label.strip()[:60] or target["provider"]
        if secret is not None and secret.strip():
            target["secret"] = secret.strip()
            target["status"] = "unverified"
            target["checked_at"] = None
        if active is True:
            for x in items:
                if x["provider"] == target["provider"]:
                    x["active"] = x["id"] == key_id
        elif active is False:
            target["active"] = False
        self._save(items)
        return self._public(target)

    def delete(self, key_id: str) -> bool:
        items = self._load()
        kept = [x for x in items if x["id"] != key_id]
        if len(kept) == len(items):
            raise Problem("not_found", 404)
        self._save(kept)
        return True

    def set_status(self, key_id: str, status: str) -> dict:
        items = self._load()
        target = next((x for x in items if x["id"] == key_id), None)
        if not target:
            raise Problem("not_found", 404)
        target["status"] = status
        target["checked_at"] = round(time.time())
        self._save(items)
        return self._public(target)

    def get_raw(self, key_id: str) -> tuple[str, str]:
        items = self._load()
        target = next((x for x in items if x["id"] == key_id), None)
        if not target:
            raise Problem("not_found", 404)
        return target["provider"], target["secret"]

    def active_key(self, provider: str) -> str:
        items = self._load()
        for x in items:
            if x["provider"] == provider and x.get("active"):
                return x["secret"]
        for x in items:
            if x["provider"] == provider:
                return x["secret"]
        if provider == "openai" and self.legacy is not None:
            return self.legacy.read()
        return ""

    def has_key(self, provider: str) -> bool:
        return bool(self.active_key(provider))

    def all_secrets(self) -> list[str]:
        secrets = [x["secret"] for x in self._load() if x.get("secret")]
        if self.legacy is not None:
            leg = self.legacy.read()
            if leg:
                secrets.append(leg)
        return secrets
