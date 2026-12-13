"""Text-model discovery; never trust descriptions, URLs, pricing or executable metadata."""

from datetime import date

from pydantic import TypeAdapter, ValidationError

from agent.core import Problem
from agent.core.models import ModelName
from agent.core.security import check_text

ROUTER = "https://openrouter.ai/api/v1"
_ID = TypeAdapter(ModelName)


def _id(raw, secret):
    try:
        key = _ID.validate_python(raw, strict=True)
        check_text(key)
    except (ValidationError, Problem):
        return None
    if (secret and secret in key) or any(p in key for p in ("..", "//", ":/")):
        return None
    return key


def clean_models(data, *, router=False, secret=""):
    """Keep only bounded identifiers for synchronous chat. Generic servers may
    omit capabilities, so discovery never promises the model can answer."""
    if not isinstance(data, dict) or not isinstance(data.get("data"), list):
        raise Problem("model_invalid", 502)
    found = {}
    for row in data["data"][:4000]:
        if not isinstance(row,dict):
            continue
        key = _id(row.get("id"), secret)
        if not key or key in found or key.endswith(":batch"):
            continue
        if router:
            arch = row.get("architecture")
            if not (isinstance(arch,dict) and arch.get("output_modalities") == ["text"]
                and isinstance(arch.get("input_modalities"), list) and "text" in arch["input_modalities"]):
                continue
        context = row.get("context_length")
        expires = row.get("expiration_date")
        if not isinstance(expires,str) or len(expires)!=10:
            expires = ""
        if expires:
            try:
                if date.fromisoformat(expires) < date.today():
                    continue
            except ValueError:
                expires = ""
        found[key] = (key, context if type(context) is int and 0 < context <= 100_000_000 else 0, expires)
        if len(found)>=2000:
            break
    return list(found.values())


def bundled():
    from .snapshot import PUBLISHED, TEXT_MODELS
    today = date.today().isoformat()
    return {"date":PUBLISHED,"endpoint":ROUTER,
            "models":[row for row in TEXT_MODELS if not row[2] or row[2]>=today]}
