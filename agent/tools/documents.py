"""Offline text statistics, extractive summarization, task and durable memory tools."""

import re
from collections import Counter
from math import sqrt

from agent.core import Problem
from agent.core.languages import label
from agent.core.models import MemoryInput, Step, TaskInput
from agent.memory import MemoryManager, normalize
from agent.memory.sqlite import SQLiteStore

from . import Outcome, Tool, ToolManager

STOP = set(
    "من في الى علي عن هذا ان مع هو و او هي التي الذي كما بين كان له هذه ذلك لا ما لم كل فين واش ديال هاد a the an that of in is for are on to and this it be with le la les des du pour en et un une qui de au est el los las para por que con del una una es se".split()
)


def split(text):
    return [p.strip() for p in re.split(r"(?<=[.!?؟؛。])\s+|\n+", text) if p.strip()]


def words(text):
    return re.findall(r"[^\W_]+", normalize(text), re.UNICODE)


def counts(text):
    return Counter(w for w in words(text) if len(w) > 1 and w not in STOP)


def summarize(text: str, lang: str):
    sentences = split(text)
    if not sentences:
        raise Problem("text_required", 422)
    freq = counts(text)

    def weight(item):
        i, s = item
        w = words(s)
        return sum(freq[t] for t in set(w)) / sqrt(1 + len(w)) + (0.15 if not i else 0)

    # Pick by relevance and then restore original reading order.
    take = max(1, min(5, (len(sentences) + 2) // 3))
    chosen = sorted(sorted(enumerate(sentences), key=weight, reverse=True)[:take])
    blocks = ["- " + s[:650] + ("…" if len(s) > 650 else "") for _, s in chosen]
    return "**" + label(lang, "extract") + "**\n\n" + "\n".join(blocks)


def stats(text: str, lang: str):
    pairs = [
        ("words", len(words(text))),
        ("chars", len(text)),
        ("lines", len(text.splitlines())),
        ("sentences", len(split(text))),
    ]
    top = " · ".join(f"{w} ({n})" for w, n in counts(text).most_common(6)) or "—"
    lines = [f"- {label(lang, k)}: **{n}**" for k, n in pairs]
    return "\n".join(lines) + f"\n- {label(lang, 'keywords')}: {top}"


def text_args(step: Step, lang: str):
    if not step.text.strip():
        raise Problem("text_required", 422)
    return {"text": step.text}


async def extract(args, lang):
    return Outcome(summarize(args["text"], lang), "extract")


async def analyze(args, lang):
    return Outcome(stats(args["text"], lang), "counted")


def register(manager: ToolManager, store: SQLiteStore, memory: MemoryManager):
    def memory_args(step, lang):
        return MemoryInput(
            title=" ".join(step.text.split())[:65],
            content=step.text,
            kind="preference" if step.target == "preference" else "fact",
        ).model_dump()

    def task_args(step, lang):
        title, _, details = step.text.partition("\n")
        return TaskInput(title=title, details=details).model_dump()

    async def create_task(args, lang):
        task = store.save_task(TaskInput(**args))
        return Outcome(
            f"{label(lang, 'task')}: {task['title']}", "persisted", (args["title"], task["title"])
        )

    async def save_memory(args, lang):
        item = store.save_memory(MemoryInput(**args))
        return Outcome(
            f"{label(lang, 'memory')}: {item['title']}", "persisted", (args["content"], item["content"])
        )

    async def recall(args, lang):
        found = memory.search(args["text"])[:10]
        result = "\n".join(f"- **{m['title']}**: {m['content']}" for m in found)
        return Outcome(result or label(lang, "none"), "queried")

    async def list_tasks(args, lang):
        result = "\n".join(f"- [{t['status']}] {t['title']}" for t in store.tasks()[:100])
        return Outcome(result or label(lang, "none"), "queried")

    manager.add(
        Tool(
            "analyze_text",
            "تحليل النصوص",
            "tools",
            "إحصاءات الكلمات والأسطر والكلمات المتكررة.",
            "/analyze القراءة مفتاح المعرفة. القراءة متعة.",
            "local",
            text_args,
            analyze,
        ),
        Tool(
            "summarize",
            "تلخيص المستندات",
            "tools",
            "يستخرج أهم الجمل بترتيبها الأصلي محليًا.",
            "/summary الشمس نجم. الأرض كوكب. تدور الأرض حول الشمس.",
            "local",
            text_args,
            extract,
        ),
        Tool(
            "create_task",
            "إضافة مهمة",
            "tools",
            "إضافة مهمة إلى لوحة العمل بعد التأكيد.",
            "/task راجع ملاحظات الاجتماع",
            "write",
            task_args,
            create_task,
        ),
        Tool(
            "list_tasks",
            "عرض المهام",
            "tools",
            "قراءة عناوين المهام وحالتها من اللوحة.",
            "/tasks",
            "read",
            lambda s, lang: {"scope": "tasks"},
            list_tasks,
        ),
        Tool(
            "remember",
            "حفظ في الذاكرة",
            "memory",
            "يحفظ معلومة صريحة أو تفضيلًا بعد موافقتك.",
            "/remember أفضل الإجابات المختصرة",
            "write",
            memory_args,
            save_memory,
        ),
        Tool(
            "recall",
            "البحث في الذاكرة",
            "memory",
            "استرجاع ما يطابق كلمات البحث من الذاكرة.",
            "/recall الإجابات",
            "read",
            text_args,
            recall,
        ),
    )
