"""Long-term memory port and language-agnostic, explainable retrieval."""

import re
import unicodedata
from typing import Protocol


class MemoryPort(Protocol):
    """Minimal persistence interface required by the recall service."""

    def memories(self) -> list[dict]: ...
    def recent(self, conversation_id: str, limit: int) -> list[dict]: ...


def normalize(text: str) -> str:
    value = unicodedata.normalize("NFKD", text.casefold()).replace("ـ", "")
    return "".join(c for c in value if not unicodedata.combining(c))


def tokens(s: str):
    return set(re.findall(r"\w{2,}", normalize(s)))


class MemoryManager:
    def __init__(self, store: MemoryPort):
        self.store = store

    def search(self, query: str = "", *, include_preferences: bool = False) -> list[dict]:
        target = normalize(query.strip())
        words = tokens(query)
        matches = []
        for m in self.store.memories():
            text = normalize(m["title"] + " " + m["content"])
            overlap = len(tokens(text) & words)
            score = overlap + 5 * (target in text)
            if include_preferences and m["kind"] == "preference":
                score += 2
            if score:
                matches.append((score, m))
        return [m for _, m in sorted(matches, key=lambda row: row[0], reverse=True)]

    def context(self, cid: str, prompt: str, recall: bool) -> tuple[list[dict], str]:
        # The caller has already added the current message. Never duplicate it.
        history = self.store.recent(cid, 9)[:-1]
        history = [{"role": m["role"], "content": m["content"][:650]} for m in history]
        if not recall:
            return history, ""
        found = self.search(prompt, include_preferences=True)[:4]
        facts = "\n".join(f"{m['title']}: {m['content'][:350]}" for m in found)
        return history, facts
