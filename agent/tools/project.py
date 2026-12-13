"""Summaries and safe, read-only exports of a virtual project tree."""

import io
import zipfile
from collections import Counter

from agent.core import Problem
from agent.core.languages import label, tr
from agent.core.models import validate_path
from agent.memory.sqlite import SQLiteStore
from agent.tools import Outcome, Tool, ToolManager


def manifest(store: SQLiteStore, folder=""):
    prefix = folder.rstrip("/") + "/" if folder else ""
    if prefix:
        validate_path(prefix + "file.txt")
    files = [f for f in store.files() if f["path"].startswith(prefix)]
    if not files:
        raise Problem("not_found", 404)
    if len(files) > 500 or sum(f["size"] for f in files) > 8 * 1024 * 1024:
        raise Problem("backup_large", 413)
    return files


def project_zip(store: SQLiteStore):
    """Build from trusted logical names, not OS filenames. Never include credentials or SQLite."""
    out = io.BytesIO()
    seen = set()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
        for f in manifest(store):
            path = validate_path(f["path"])
            if path.casefold() in seen:
                raise Problem("file_conflict", 409)
            seen.add(path.casefold())
            archive.writestr("workspace/" + path, store.file(path)["content"].encode())
    return out.getvalue()


def register(manager: ToolManager, store: SQLiteStore):
    def prepare(step, lang):
        names = manifest(store, step.text.strip())
        return {"files": {f["path"]: f["revision"] for f in names}}

    async def inspect(args, lang):
        lines = 0
        tests = []
        counts = Counter()
        files = args["files"]
        for path, revision in files.items():
            file = store.file(path)
            if file["revision"] != revision:
                raise Problem("file_conflict", 409)
            lines += len(file["content"].splitlines())
            counts[path.rsplit(".", 1)[-1]] += 1
            if path.rsplit("/", 1)[-1].startswith("test_") or path.endswith(
                ("_test.py", ".test.js", ".test.ts")
            ):
                tests.append(path)
        title = tr(
            lang,
            "ملفات الاختبار المحتملة",
            "ملفات الاختبار المحتملة",
            "Potential test files",
            "Fichiers de test potentiels",
            "Posibles archivos de prueba",
        )
        result = f"**{label(lang, 'files')}: {len(files)}** · {label(lang, 'lines')}: {lines}\n\n"
        result += " · ".join(f"`.{ext}`: {num}" for ext, num in counts.most_common())
        result += f"\n\n{title}: {len(tests)}\n" + "\n".join("- `" + name + "`" for name in tests[:30])
        return Outcome(result, "counted")

    manager.add(
        Tool(
            "inspect_project",
            "تحليل مشروع",
            "files",
            "عدد الأسطر والملفات واللغات وملفات الاختبار داخل مجلد.",
            "/inspect word_stats",
            "read",
            prepare,
            inspect,
        )
    )
