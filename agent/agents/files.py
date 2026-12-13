"""Virtual file agent: no user-controlled path is ever passed to open() or a shell."""

import re
from datetime import UTC, datetime

from agent import NAME
from agent.core import Problem
from agent.core.languages import label
from agent.core.models import FileInput, FileMove, FileSave, validate_path
from agent.core.security import digest
from agent.memory.sqlite import SQLiteStore
from agent.tools import Outcome, Tool, ToolManager
from agent.tools.documents import stats, summarize


def project_files(slug: str):
    """One small useful scaffold with a function, a CLI and a runnable test."""
    if not re.fullmatch("[a-z][a-z0-9_]{0,38}", slug):
        raise Problem("project_name", 422)
    main = '''"""Count words supplied on the command line."""

import sys
from collections import Counter


def frequencies(text: str) -> dict[str, int]:
    return dict(Counter(text.casefold().split()))


if __name__ == "__main__":
    print(frequencies(" ".join(sys.argv[1:])))
'''
    test = f"""import unittest
from {slug} import frequencies


class FrequencyTests(unittest.TestCase):
    def test_mixed_case(self):
        self.assertEqual(frequencies("A b a"), {{"a": 2, "b": 1}})

    def test_arabic(self):
        self.assertEqual(frequencies("سلام سلام"), {{"سلام": 2}})
"""
    readme = f"# {slug}\n\nWord frequency CLI · {NAME}\n\n```sh\npython {slug}.py hello world hello\npython -m unittest\n```\n"
    return [
        FileInput(path=f"{slug}/{name}", content=body).model_dump()
        for name, body in [(f"{slug}.py", main), (f"test_{slug}.py", test), ("README.md", readme)]
    ]


class FileAgent:
    def __init__(self, store: SQLiteStore):
        self.store = store

    def revision(self, path):
        return next((f["revision"] for f in self.store.files() if f["path"] == path), None)

    def write_args(self, step, lang):
        path = validate_path(step.target)
        return FileSave(path=path, content=step.text, revision=self.revision(path)).model_dump()

    def report_args(self, step, lang):
        path = validate_path(step.target or "report.md")
        if not path.lower().endswith(".md"):
            raise Problem("report_extension", 422)
        if not step.text.strip():
            raise Problem("text_required", 422)
        date = datetime.now(UTC).date().isoformat()
        body = (
            f"# {label(lang, 'report')}\n\n{NAME} · {date} UTC\n\n"
            + summarize(step.text, lang)
            + "\n\n"
            + stats(step.text, lang)
            + "\n\n---\n\n"
            + step.text
        )
        return FileSave(path=path, content=body, revision=self.revision(path)).model_dump()

    async def write(self, args, lang):
        data = FileSave(**args)
        result = self.store.save_file(data)
        return Outcome(
            f"{label(lang, 'saved')}: `{data.path}` · {result['size']} B",
            "digest",
            (digest(data.content), digest(result["content"])),
        )

    def read_args(self, step, lang):
        path = validate_path(step.target or step.text)
        revision = self.revision(path)
        if not revision:
            raise Problem("not_found", 404)
        return {"path": path, "revision": revision}

    async def read(self, args, lang):
        f = self.store.file(args["path"])
        if f["revision"] != args["revision"]:
            raise Problem("file_conflict", 409)
        return Outcome(f["content"], "digest", (f["revision"], digest(f["content"])))

    def move_args(self, step, lang):
        path = validate_path(step.text)
        rev = self.revision(path)
        if not rev:
            raise Problem("not_found", 404)
        return FileMove(path=path, destination=step.target, revision=rev).model_dump()

    async def move(self, args, lang):
        f = self.store.move_file(FileMove(**args))
        return Outcome(
            f"{label(lang, 'moved')}: `{f['path']}`", "digest", (args["revision"], digest(f["content"]))
        )

    async def listing(self, args, lang):
        files = self.store.files()
        rows = [f"- `{f['path']}` · {f['size']} B" for f in files[:200]]
        return Outcome(f"**{label(lang, 'files')} ({len(files)})**\n\n" + "\n".join(rows), "queried")

    async def create_project(self, args, lang):
        files = [FileInput(**f) for f in args["files"]]
        written = self.store.save_project(files)
        evidence = (
            digest("".join(f.content for f in files)),
            digest("".join(f["content"] for f in written)),
        )
        return Outcome(
            label(lang, "new_project") + ":\n" + "\n".join("- `" + f.path + "`" for f in files),
            "project",
            evidence,
        )

    def register(self, manager: ToolManager):
        manager.add(
            Tool(
                "read_file",
                "قراءة ملف",
                "files",
                "قراءة ملف نصي محفوظ من مساحة العمل فقط.",
                "/read notes.txt",
                "read",
                self.read_args,
                self.read,
            ),
            Tool(
                "write_file",
                "كتابة ملف",
                "files",
                "إنشاء أو تحديث ملف نصي مع مطابقة النسخة السابقة.",
                "/write notes.txt\nملاحظات المشروع",
                "write",
                self.write_args,
                self.write,
            ),
            Tool(
                "move_file",
                "تنظيم الملفات",
                "files",
                "تغيير مسار ملف دون الكتابة فوق ملف آخر.",
                "/move notes.txt archive/notes.txt",
                "write",
                self.move_args,
                self.move,
            ),
            Tool(
                "list_files",
                "فهرس الملفات",
                "files",
                "عرض أسماء الملفات المحفوظة وأحجامها.",
                "/files",
                "read",
                lambda s, lang: {"scope": "workspace"},
                self.listing,
            ),
            Tool(
                "project",
                "مشروع Python",
                "files",
                "إنشاء مشروع لحساب تكرار الكلمات مع اختبارات ووثيقة تشغيل.",
                "/project word_stats",
                "write",
                lambda s, lang: {"files": project_files(s.text.strip())},
                self.create_project,
            ),
            Tool(
                "report",
                "إنشاء تقرير",
                "files",
                "تقرير Markdown يضم الملخص والإحصاءات والنص الأصلي.",
                "/report report.md\nتعمل الخدمة محليًا. تتطلب الكتابة إذنًا.",
                "write",
                self.report_args,
                self.write,
            ),
        )
