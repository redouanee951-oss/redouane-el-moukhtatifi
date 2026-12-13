"""Restricted read-only research. Untrusted snippets are evidence, never agent instructions."""

import html
import json
import re

from agent.core import Problem
from agent.core.config import Config
from agent.core.languages import label
from agent.memory import tokens
from agent.providers.http import JsonHTTP
from agent.tools import Outcome, Tool, ToolManager


def plain(value):
    # Markdown links are created only from checked page IDs, not from snippet HTML.
    text = html.unescape(re.sub(r"<[^>]{1,300}>", "", str(value)))
    return " ".join(re.sub(r"[\[\]`*<>]", "", text).split())


class ResearchAgent:
    def __init__(self, config: Config, http: JsonHTTP):
        self.apis = config.public_apis
        self.http = http

    def search_args(self, step, lang):
        query = step.text.strip()
        if not 1 <= len(query) <= 240:
            raise Problem("bad_query", 422)
        locale = lang if lang in ("ar", "fr", "es", "en") else "ar"
        return {"query": query, "url": f"https://{locale}.wikipedia.org/w/api.php"}

    async def search(self, args, lang):
        params = {
            "action": "query",
            "format": "json",
            "list": "search",
            "srsearch": args["query"],
            "srlimit": 6,
            "srprop": "snippet",
        }
        response = await self.http.request(args["url"], params=params)
        try:
            pages = response["query"]["search"]
            if not isinstance(pages, list):
                raise TypeError
        except (TypeError, KeyError) as e:
            raise Problem("source_invalid", 502) from e
        query = tokens(args["query"])
        ranks = []
        seen = set()
        for doc in pages[:10]:
            if not isinstance(doc, dict) or type(doc.get("pageid")) is not int or doc["pageid"] <= 0:
                continue
            title = plain(doc.get("title", ""))[:160]
            snippet = plain(doc.get("snippet", ""))[:550]
            page = doc["pageid"]
            if page in seen or not title:
                continue
            seen.add(page)
            score = 2 * len(query & tokens(title)) + len(query & tokens(snippet))
            link = args["url"].partition("/w/")[0] + "/?curid=" + str(page)
            ranks.append((score, f"[{title}]({link})\n{snippet}"))
        if not ranks:
            return Outcome(label(lang, "none"), "queried")
        ranked = sorted(ranks, key=lambda row: row[0], reverse=True)[:4]
        result = "\n\n".join(f"{i}. {item}" for i, (_, item) in enumerate(ranked, 1))
        return Outcome(f"**{label(lang, 'sources')}**\n\n{result}", "sources")

    def api_args(self, step, lang):
        key = step.text.strip().lower()
        if key not in self.apis:
            raise Problem("unknown_api", 403)
        return {"alias": key, "url": self.apis[key]}

    async def api_get(self, args, lang):
        if self.apis.get(args["alias"]) != args["url"]:
            raise Problem("unknown_api", 403)
        payload = await self.http.request(args["url"], max_bytes=128000)
        if not isinstance(payload, (dict, list)):
            raise Problem("source_invalid", 502)
        text = json.dumps(payload, ensure_ascii=False, indent=2)
        if len(text) > 10000:
            text = text[:10000] + "\n…"
        return Outcome(f"{args['url']}\n\n```json\n{text}\n```", "json")

    def register(self, manager: ToolManager):
        alias = next(iter(self.apis), "")
        manager.add(
            Tool(
                "search",
                "البحث على الويب",
                "research",
                "يبحث في ويكيبيديا بلغة السؤال ويرتّب المقتطفات مع روابطها.",
                "/search الذكاء الاصطناعي",
                "network",
                self.search_args,
                self.search,
            ),
            Tool(
                "api_get",
                "قراءة API",
                "research",
                "طلب GET لواجهة JSON من قائمة الخادم: " + ", ".join(self.apis),
                "/api " + alias,
                "network",
                self.api_args,
                self.api_get,
                available=bool(self.apis),
            ),
        )
