"""Explicit, repeatable live smoke test. No private messages, file names, keys or provider text printed."""

import argparse
import asyncio
import json
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from agent.agents.brain import Brain
from agent.core import Problem
from agent.core.config import Config, local_host
from agent.core.models import ChatInput, Decision, Preferences


async def check(b: Brain, text: str):
    # Explicit --sources grants only the fixed demonstration search/API requests below.
    rid = b.submit(ChatInput(message=text))["id"]
    await b.jobs[rid]
    run = b.store.run(rid)
    if not run.preview or run.preview["tool"] not in ("search", "api_get"):
        raise Problem(run.error or "unexpected_approval")
    b.decide(rid, Decision(challenge=run.challenge, allow=True))
    await b.jobs[rid]
    final = b.store.run(rid)
    if final.status != "succeeded":
        raise Problem(final.error or "check_failed")
    return {"ok": True, "verified": final.steps[0].verification}


async def main(args):
    cfg = Config()
    if args.target != "cloud" and not local_host(urlsplit(cfg.ollama_url).hostname):
        raise SystemExit("This probe only accepts loopback Ollama.")
    if args.target == "local-pair":
        # Explicitly suppress any cloud key; exercise the compatible protocol on the same Ollama host.
        cfg = Config(
            _env_file=None,
            ollama_url=cfg.ollama_url,
            ollama_model=cfg.ollama_model,
            openai_base_url=cfg.ollama_url + "/v1",
            openai_model=cfg.ollama_model,
            openai_api_key="",
            allow_keyless_openai=True,
            provider="ollama",
        )
    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        b = Brain(cfg, Path(tmp))
        providers = {"local-pair": ["ollama", "openai"], "ollama": ["ollama"], "cloud": ["openai"]}[
            args.target
        ]
        for provider in providers:
            try:
                p = Preferences(
                    provider=provider, ollama_model=cfg.ollama_model, openai_model=cfg.openai_model
                )
                if provider == "ollama":
                    names = await b.models.ollama.models()
                    results["tags"] = {"ok": bool(names), "count": len(names)}
                results[provider] = await b.models.probe(p)
                results[provider]["target"] = (
                    "loopback"
                    if local_host(urlsplit(b.models.get(p).endpoint).hostname)
                    else "configured-remote"
                )
            except Problem as err:
                results[provider] = {"ok": False, "error": err.code}
        if args.sources:
            for name, text in [("wikipedia", "ابحث عن الرباط"), ("fastapi", "/api fastapi")]:
                try:
                    results[name] = await check(b, text)
                except Problem as err:
                    results[name] = {"ok": False, "error": err.code}
        await b.shutdown()
    print(json.dumps(results, indent=2))
    return int(not all(r["ok"] for r in results.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--target",
        choices=("ollama", "local-pair", "cloud"),
        default="ollama",
        help="cloud uses REM_OPENAI_API_KEY from the environment, may incur a charge",
    )
    parser.add_argument(
        "--sources", action="store_true", help="Allow two public example queries over HTTPS"
    )
    raise SystemExit(asyncio.run(main(parser.parse_args())))
