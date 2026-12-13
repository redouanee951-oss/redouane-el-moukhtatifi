"""Unified AI Provider Manager supporting 18+ providers, native protocols, streaming, and fallback."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from typing import Protocol
from urllib.parse import urlsplit

from pydantic import TypeAdapter, ValidationError

from agent.core import Problem
from agent.core.config import Config, local_host
from agent.core.models import ModelName, Preferences
from agent.core.security import CredentialStore, check_text

from .directory import ROUTER, clean_models
from .http import JsonHTTP
from .registry import PROVIDER_MAP, PROVIDERS, ProviderSpec


class ChatProvider(Protocol):
    endpoint: str
    confirm: bool

    async def complete(
        self, prefs: Preferences, messages: list[dict], *, structured: bool, budget: int
    ) -> str: ...


def _clean_output(output: str) -> str:
    cleaned = re.sub(r"<think>.*?(?:</think>|$)", "", output, flags=re.S | re.I).strip()
    if not cleaned:
        # If a reasoning model spent its entire budget inside <think>, strip tags instead of failing silently.
        cleaned = re.sub(r"</?think>", "", output, flags=re.I).strip()
    if not cleaned or len(cleaned) > 40000:
        raise Problem("model_invalid", 502)
    check_text(cleaned)
    return cleaned


def _multimodal(messages: list[dict]) -> list[dict]:
    """Convert embedded data:image/... base64 attachments into real OpenAI Vision multimodal blocks."""
    out = []
    pattern = re.compile(r"(data:image/[a-zA-Z0-9.+-]+;base64,[A-Za-z0-9+/=]+)")
    for m in messages:
        content = m.get("content")
        if m.get("role") == "user" and isinstance(content, str) and "data:image/" in content:
            match = pattern.search(content)
            if match:
                img_url = match.group(1)
                text = pattern.sub("", content).strip() or "صف هذه الصورة وحلّلها."
                out.append(
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": text[:16000]},
                            {"type": "image_url", "image_url": {"url": img_url}},
                        ],
                    }
                )
                continue
        out.append(m)
    return out


class Ollama:
    def __init__(self, cfg: Config, http: JsonHTTP):
        self.http = http
        self.endpoint = cfg.ollama_url
        self.confirm = not local_host(urlsplit(self.endpoint).hostname)
        self.timeout = cfg.timeout_seconds

    @staticmethod
    def validate(model: str):
        if "cloud" in model.casefold() or ".." in model or "://" in model:
            raise Problem("local_model_only", 422)

    async def models(self):
        result = await self.http.request(self.endpoint + "/api/tags", deadline=4, service="model")
        names = []
        if not isinstance(result, dict) or not isinstance(result.get("models"), list):
            raise Problem("model_invalid", 502)
        for item in result["models"]:
            try:
                name = TypeAdapter(ModelName).validate_python(item["name"])
                self.validate(name)
                names.append(name)
            except (TypeError, KeyError, ValidationError, Problem):
                continue
        return names

    async def complete(self, prefs, messages, *, structured, budget, on_chunk: Callable[[str], None] | None = None):
        self.validate(prefs.model)
        use_stream = on_chunk is not None and not structured
        body = {
            "model": prefs.model,
            "messages": messages,
            "stream": use_stream,
            "options": {"temperature": 0 if structured else prefs.temperature, "num_predict": budget},
        }
        if structured:
            body["format"] = "json"
        if use_stream:
            parts: list[str] = []
            async for line in self.http.stream_lines(
                self.endpoint + "/api/chat", data=body, deadline=self.timeout, service="model"
            ):
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                piece = obj.get("message", {}).get("content", "")
                if piece:
                    parts.append(piece)
                    on_chunk(piece)
                if obj.get("done"):
                    break
            return "".join(parts)
        result = await self.http.request(
            self.endpoint + "/api/chat", data=body, deadline=self.timeout, service="model"
        )
        try:
            return result["message"]["content"]
        except (TypeError, KeyError) as e:
            raise Problem("model_invalid", 502) from e


class OpenAICompatible:
    confirm = True

    def __init__(
        self,
        cfg: Config,
        vault: CredentialStore,
        http: JsonHTTP,
        *,
        provider_id: str = "openai",
        endpoint: str | None = None,
        keys=None,
    ):
        self.cfg = cfg
        self.vault = vault
        self.http = http
        self.provider_id = provider_id
        self.endpoint = (endpoint or cfg.openai_base_url).rstrip("/")
        self.keys = keys
        self.confirm = provider_id == "openai"

    def key(self, override: str | None = None):
        if override is not None:
            return override
        if self.cfg.demo and not self.cfg.allow_keyless_openai:
            raise Problem("demo_restricted", 403)
        key = self.keys.active_key(self.provider_id) if self.keys is not None else ""
        if not key and self.provider_id == "openai":
            key = self.vault.read()
        if not key and not self.cfg.allow_keyless_openai:
            raise Problem("key_required", 409)
        return key

    async def discover(self, *, public=False, token_override: str | None = None):
        if self.cfg.demo:
            raise Problem("demo_restricted", 403)
        endpoint = ROUTER if public else self.endpoint
        token = "" if endpoint == ROUTER else self.key(token_override)
        result = await self.http.request(
            endpoint + "/models", token=token, deadline=18, max_bytes=4_000_000, service="model"
        )
        return {"endpoint": endpoint, "models": clean_models(result, router=endpoint == ROUTER, secret=token)}

    async def complete(
        self,
        prefs,
        messages,
        *,
        structured,
        budget,
        on_chunk: Callable[[str], None] | None = None,
        token_override: str | None = None,
    ):
        use_stream = on_chunk is not None and not structured
        body = {
            "model": prefs.model,
            "messages": _multimodal(messages),
            "stream": use_stream,
            "temperature": 0 if structured else prefs.temperature,
            "max_tokens": budget,
        }
        if self.endpoint == "https://api.openai.com/v1" and re.match(
            r"^(?:o[1-9]|gpt-[5-9])(?:[.-]|$)", prefs.model
        ):
            body["max_completion_tokens"] = body.pop("max_tokens")
            del body["temperature"]
        if structured:
            body["response_format"] = {"type": "json_object"}
        tok = self.key(token_override)
        if use_stream:
            parts: list[str] = []
            async for line in self.http.stream_lines(
                self.endpoint + "/chat/completions",
                data=body,
                token=tok,
                deadline=self.cfg.timeout_seconds,
                service="model",
            ):
                if not line.startswith("data:"):
                    continue
                raw = line[5:].strip()
                if raw == "[DONE]":
                    break
                try:
                    obj = json.loads(raw)
                    piece = obj["choices"][0]["delta"].get("content") or ""
                except (ValueError, KeyError, IndexError, TypeError):
                    continue
                if piece:
                    parts.append(piece)
                    on_chunk(piece)
            return "".join(parts)
        result = await self.http.request(
            self.endpoint + "/chat/completions",
            data=body,
            token=tok,
            deadline=self.cfg.timeout_seconds,
            service="model",
        )
        try:
            return result["choices"][0]["message"]["content"]
        except (TypeError, IndexError, KeyError) as e:
            raise Problem("model_invalid", 502) from e


class AnthropicAdapter:
    """Native Anthropic Messages API (/v1/messages) with x-api-key and SSE streaming."""

    confirm = False

    def __init__(self, cfg: Config, http: JsonHTTP, keys=None, endpoint: str = "https://api.anthropic.com/v1"):
        self.cfg = cfg
        self.http = http
        self.keys = keys
        self.endpoint = endpoint.rstrip("/")

    def key(self, override: str | None = None):
        if override is not None:
            return override
        if self.cfg.demo:
            raise Problem("demo_restricted", 403)
        key = self.keys.active_key("anthropic") if self.keys is not None else ""
        if not key:
            raise Problem("key_required", 409)
        return key

    @staticmethod
    def _split_system(messages: list[dict]) -> tuple[str, list[dict]]:
        sys_parts, chat = [], []
        for m in messages:
            if m.get("role") == "system":
                sys_parts.append(str(m.get("content", "")))
            else:
                chat.append({"role": m.get("role", "user"), "content": str(m.get("content", ""))})
        return "\n\n".join(sys_parts), chat or [{"role": "user", "content": "Hello"}]

    async def complete(
        self,
        prefs,
        messages,
        *,
        structured,
        budget,
        on_chunk: Callable[[str], None] | None = None,
        token_override: str | None = None,
    ):
        system, chat = self._split_system(messages)
        use_stream = on_chunk is not None and not structured
        body = {
            "model": prefs.model,
            "max_tokens": budget,
            "temperature": 0 if structured else prefs.temperature,
            "messages": chat,
            "stream": use_stream,
        }
        if system:
            body["system"] = system
        headers = {"x-api-key": self.key(token_override), "anthropic-version": "2023-06-01"}
        if use_stream:
            parts: list[str] = []
            async for line in self.http.stream_lines(
                self.endpoint + "/messages",
                data=body,
                extra_headers=headers,
                deadline=self.cfg.timeout_seconds,
                service="model",
            ):
                if not line.startswith("data:"):
                    continue
                try:
                    obj = json.loads(line[5:].strip())
                except ValueError:
                    continue
                if obj.get("type") == "content_block_delta":
                    piece = obj.get("delta", {}).get("text", "")
                    if piece:
                        parts.append(piece)
                        on_chunk(piece)
            return "".join(parts)
        result = await self.http.request(
            self.endpoint + "/messages",
            data=body,
            extra_headers=headers,
            deadline=self.cfg.timeout_seconds,
            service="model",
        )
        try:
            blocks = result["content"]
            return "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        except (TypeError, KeyError) as e:
            raise Problem("model_invalid", 502) from e


class CohereAdapter:
    """Native Cohere v2 Chat API (/v2/chat) with SSE streaming."""

    confirm = False

    def __init__(self, cfg: Config, http: JsonHTTP, keys=None, endpoint: str = "https://api.cohere.com/v2"):
        self.cfg = cfg
        self.http = http
        self.keys = keys
        self.endpoint = endpoint.rstrip("/")

    def key(self, override: str | None = None):
        if override is not None:
            return override
        if self.cfg.demo:
            raise Problem("demo_restricted", 403)
        key = self.keys.active_key("cohere") if self.keys is not None else ""
        if not key:
            raise Problem("key_required", 409)
        return key

    async def complete(
        self,
        prefs,
        messages,
        *,
        structured,
        budget,
        on_chunk: Callable[[str], None] | None = None,
        token_override: str | None = None,
    ):
        use_stream = on_chunk is not None and not structured
        body = {
            "model": prefs.model,
            "messages": messages,
            "max_tokens": budget,
            "temperature": 0 if structured else prefs.temperature,
            "stream": use_stream,
        }
        tok = self.key(token_override)
        if use_stream:
            parts: list[str] = []
            async for line in self.http.stream_lines(
                self.endpoint + "/chat",
                data=body,
                token=tok,
                deadline=self.cfg.timeout_seconds,
                service="model",
            ):
                if not line.startswith("data:"):
                    continue
                try:
                    obj = json.loads(line[5:].strip())
                except ValueError:
                    continue
                if obj.get("type") == "content-delta":
                    piece = obj.get("delta", {}).get("message", {}).get("content", {}).get("text", "")
                    if piece:
                        parts.append(piece)
                        on_chunk(piece)
            return "".join(parts)
        result = await self.http.request(
            self.endpoint + "/chat",
            data=body,
            token=tok,
            deadline=self.cfg.timeout_seconds,
            service="model",
        )
        try:
            blocks = result["message"]["content"]
            return "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        except (TypeError, KeyError) as e:
            raise Problem("model_invalid", 502) from e


class PollinationsAdapter:
    """Free keyless cloud AI via Pollinations OpenAI-compatible endpoint (no API key, no download)."""

    confirm = False

    def __init__(self, cfg: Config, http: JsonHTTP, endpoint: str = "https://text.pollinations.ai"):
        self.cfg = cfg
        self.http = http
        self.endpoint = endpoint.rstrip("/")

    async def complete(self, prefs, messages, *, structured, budget, on_chunk=None):
        body = {
            "model": prefs.model or "openai-fast",
            "messages": _multimodal(messages),
            "stream": False,
        }
        result = await self.http.request(
            self.endpoint + "/openai",
            data=body,
            deadline=max(self.cfg.timeout_seconds, 25),
            service="model",
        )
        try:
            text = result["choices"][0]["message"]["content"]
            if on_chunk is not None and text:
                on_chunk(text)
            return text
        except (TypeError, IndexError, KeyError) as e:
            raise Problem("model_invalid", 502) from e


class ModelHub:
    def __init__(self, cfg: Config, vault: CredentialStore, http: JsonHTTP, keys=None):
        self.cfg = cfg
        self.http = http
        self.keys = keys
        self.ollama = Ollama(cfg, http)
        self.compatible = OpenAICompatible(cfg, vault, http, provider_id="openai", keys=keys)
        self.adapters: dict[str, ChatProvider] = {"ollama": self.ollama, "openai": self.compatible}
        for spec in PROVIDERS:
            if spec.id in self.adapters:
                continue
            if spec.protocol == "pollinations":
                self.adapters[spec.id] = PollinationsAdapter(cfg, http, endpoint=spec.endpoint)
            elif spec.protocol == "anthropic":
                self.adapters[spec.id] = AnthropicAdapter(cfg, http, keys=keys, endpoint=spec.endpoint)
            elif spec.protocol == "cohere":
                self.adapters[spec.id] = CohereAdapter(cfg, http, keys=keys, endpoint=spec.endpoint)
            elif spec.protocol == "openai":
                self.adapters[spec.id] = OpenAICompatible(
                    cfg, vault, http, provider_id=spec.id, endpoint=spec.endpoint, keys=keys
                )

    def local_status(self, prefs: Preferences):
        local = self.adapters.get("device")
        return {"device": local.describe(prefs.device_model)} if local else {}

    def get(self, prefs: Preferences):
        if prefs.provider not in self.adapters:
            raise Problem("model_required", 409)
        return self.adapters[prefs.provider]

    async def _call_adapter(self, adapter, prefs, messages, *, structured, budget, on_chunk=None):
        if on_chunk is not None and not structured:
            try:
                return await adapter.complete(
                    prefs, messages, structured=False, budget=budget, on_chunk=on_chunk
                )
            except TypeError:
                # Adapters that don't accept on_chunk (e.g. test doubles or device engine)
                pass
        return await adapter.complete(prefs, messages, structured=structured, budget=budget)

    async def generate(
        self,
        prefs: Preferences,
        messages: list[dict],
        *,
        structured=False,
        budget=None,
        on_chunk: Callable[[str], None] | None = None,
    ):
        limit = budget or prefs.max_tokens
        try:
            output = await self._call_adapter(
                self.get(prefs), prefs, messages, structured=structured, budget=limit, on_chunk=on_chunk
            )
            if not isinstance(output, str):
                raise Problem("model_invalid", 502)
            return _clean_output(output)
        except Problem as primary_err:
            fb = getattr(prefs, "fallback_provider", "")
            if (
                not structured
                and fb
                and fb != prefs.provider
                and fb in self.adapters
                and primary_err.code in ("model_unavailable", "model_timeout", "model_rate", "model_error", "model_auth")
            ):
                fb_prefs = prefs.model_copy(update={"provider": fb})
                output = await self._call_adapter(
                    self.adapters[fb], fb_prefs, messages, structured=False, budget=limit, on_chunk=on_chunk
                )
                if not isinstance(output, str):
                    raise Problem("model_invalid", 502) from primary_err
                cleaned = _clean_output(output)
                notice = f"\n\n*(ملاحظة: تعذّر المزوّد الأساسي `{prefs.provider}`، فتم الرد عبر المزوّد البديل `{fb}`.)*"
                return cleaned + notice
            raise

    async def probe(self, prefs: Preferences):
        if prefs.provider == "offline":
            raise Problem("model_required", 409)
        start = time.monotonic()
        await self.generate(
            prefs, [{"role": "user", "content": "Respond with the word OK only."}], budget=16
        )
        return {
            "provider": prefs.provider,
            "model": prefs.model,
            "ok": True,
            "latency_ms": round(1000 * (time.monotonic() - start)),
        }

    async def test_key(self, provider_id: str, raw_key: str) -> dict:
        spec: ProviderSpec | None = PROVIDER_MAP.get(provider_id)
        if not spec or provider_id not in self.adapters:
            raise Problem("not_found", 404)
        adapter = self.adapters[provider_id]
        model = spec.models[0].id if spec.models else "gpt-4o-mini"
        prefs = Preferences(provider=provider_id, provider_models={provider_id: model}, openai_model=model)
        start = time.monotonic()
        try:
            await adapter.complete(
                prefs,
                [{"role": "user", "content": "OK"}],
                structured=False,
                budget=8,
                token_override=raw_key,
            )
            return {"status": "valid", "latency_ms": round(1000 * (time.monotonic() - start))}
        except Problem as e:
            if e.code == "model_auth":
                return {"status": "invalid", "error": e.code, "latency_ms": round(1000 * (time.monotonic() - start))}
            return {"status": "unverified", "error": e.code, "latency_ms": round(1000 * (time.monotonic() - start))}
