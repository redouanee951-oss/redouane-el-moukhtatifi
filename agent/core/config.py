"""Settings are resolved on the server. A browser cannot redefine trusted destinations."""

import ipaddress
import re
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from .models import Language, ModelName, Provider


def local_host(host: str | None) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host or "").is_loopback
    except ValueError:
        return False


def check_url(raw: str, public_only: bool = False) -> str:
    u = urlsplit(raw)
    if (
        not u.hostname
        or u.username is not None
        or u.password is not None
        or u.query
        or u.fragment
        or "\\" in raw
        or any(c.isspace() for c in raw)
        or u.port == 0
    ):
        raise ValueError("Expected a base URL without userinfo, query or fragment")
    if public_only and local_host(u.hostname):
        raise ValueError("A public API alias cannot point to loopback")
    if u.scheme != "https" and not (u.scheme == "http" and local_host(u.hostname) and not public_only):
        raise ValueError("Use HTTPS, except for loopback model servers")
    return raw.rstrip("/")


class Config(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="REM_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )
    host: str = "127.0.0.1"
    port: int = Field(8000, ge=1, le=65535)
    data_dir: Path = Path(".rem")
    auth_token: SecretStr = SecretStr("")
    provider: Provider = "ollama"
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: ModelName = "qwen2.5:0.5b"
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: ModelName = "gpt-4o-mini"
    openai_api_key: SecretStr = SecretStr("")
    allow_keyless_openai: bool = False
    language: Language = "auto"
    timeout_seconds: int = Field(90, ge=3, le=300)
    requests_per_minute: int = Field(180, ge=5, le=3000)
    enable_sandbox: bool = False
    public_apis: dict[str, str] = {"fastapi": "https://api.github.com/repos/fastapi/fastapi"}
    # Temporary, multi-session preview. Isolated from the normal database, no secrets or code execution.
    demo: bool = False

    @field_validator("ollama_url", "openai_base_url")
    @classmethod
    def model_url(cls, v: str) -> str:
        return check_url(v)

    @field_validator("public_apis")
    @classmethod
    def allowed_apis(cls, aliases: dict[str, str]) -> dict[str, str]:
        for alias, url in aliases.items():
            if not re.fullmatch("[a-z0-9_-]{1,32}", alias):
                raise ValueError("Invalid public API alias")
            check_url(url, public_only=True)
        return aliases

    @model_validator(mode="after")
    def safe_defaults(self):
        if self.provider == "device":
            raise ValueError("Use the installed Android app for the on-device adapter")
        token = self.auth_token.get_secret_value()
        if token and (len(token) < 24 or not token.isascii() or any(c.isspace() for c in token)):
            raise ValueError("REM_AUTH_TOKEN must be at least 24 ASCII characters without spaces")
        if not local_host(self.host) and not (token or self.demo):
            raise ValueError("Set REM_AUTH_TOKEN before binding to a non-loopback address")
        if self.demo:
            if token or self.openai_api_key.get_secret_value() or self.enable_sandbox:
                raise ValueError("Do not configure credentials or a sandbox in preview mode")
            if not local_host(urlsplit(self.ollama_url).hostname):
                raise ValueError("Preview requires a loopback Ollama server")
            if self.allow_keyless_openai and not local_host(urlsplit(self.openai_base_url).hostname):
                raise ValueError("Preview requires a loopback compatible server")
        return self
