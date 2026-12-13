"""Maintainer task: python -m scripts.update_directory. Inspect the diff before release."""

import argparse
import asyncio
import json
from datetime import date
from pathlib import Path

from agent.providers.directory import ROUTER, clean_models
from agent.providers.http import JsonHTTP


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--from-file", type=Path, help="previously saved public /models response")
    args = p.parse_args()
    payload = (
        json.loads(args.from_file.read_bytes())
        if args.from_file
        else asyncio.run(
            JsonHTTP().request(ROUTER + "/models", max_bytes=4_000_000, service="model", deadline=30)
        )
    )
    rows = clean_models(payload, router=True)
    if not rows:
        raise ValueError("Refusing to overwrite directory with no chat candidates")
    root = Path(__file__).resolve().parents[1]
    out = root / "agent/providers/snapshot.py"
    header = (
        '"""Public OpenRouter IDs for interactive text. Not bundled models, prices or entitlements.\n'
        'Source: https://openrouter.ai/api/v1/models · python -m scripts.update_directory\n"""\n\n'
        f'PUBLISHED = "{date.today().isoformat()}"\nTEXT_MODELS = (\n'
    )
    table = "".join(f'    ("{key}", {context}, "{expiry}"),\n' for key, context, expiry in rows)
    out.write_text(header + table + ")\n", encoding="utf8")
    print(f"{len(rows)} public text IDs, {sum(k.endswith(':free') for k, *_ in rows)} :free routes")


if __name__ == "__main__":
    main()
