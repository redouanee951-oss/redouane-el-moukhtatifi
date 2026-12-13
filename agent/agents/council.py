"""Independent Multi-Model Council Agent. Queries multiple AI models in parallel without touching the main agent."""

from __future__ import annotations

import asyncio
import time

from agent.core import Problem


async def ask_council(brain, prompt: str, targets: list[dict]) -> dict:
    started = time.monotonic()
    base = brain.store.prefs()

    async def query_one(item: dict) -> dict:
        prov = str(item.get("provider", ""))
        mod = str(item.get("model", ""))
        t0 = time.monotonic()
        try:
            patch = {"provider": prov}
            if prov == "ollama":
                patch["ollama_model"] = mod
            elif prov == "openai":
                patch["openai_model"] = mod
            elif prov == "device":
                patch["device_model"] = mod
            else:
                patch["provider_models"] = {**base.provider_models, prov: mod}
            prefs = base.model_copy(update=patch)
            answer = await brain.models.generate(
                prefs, [{"role": "user", "content": prompt}], budget=min(base.max_tokens, 512)
            )
            return {
                "provider": prov,
                "model": mod,
                "status": "ok",
                "answer": answer,
                "latency_ms": round(1000 * (time.monotonic() - t0)),
            }
        except Problem as e:
            return {
                "provider": prov,
                "model": mod,
                "status": "error",
                "error": e.code,
                "answer": "",
                "latency_ms": round(1000 * (time.monotonic() - t0)),
            }
        except Exception:
            return {
                "provider": prov,
                "model": mod,
                "status": "error",
                "error": "internal_error",
                "answer": "",
                "latency_ms": round(1000 * (time.monotonic() - t0)),
            }

    limited = targets[:12]
    responses = await asyncio.gather(*(query_one(t) for t in limited))
    ok_count = sum(1 for r in responses if r["status"] == "ok")
    return {
        "prompt": prompt,
        "total": len(responses),
        "succeeded": ok_count,
        "duration_ms": round(1000 * (time.monotonic() - started)),
        "responses": list(responses),
    }
