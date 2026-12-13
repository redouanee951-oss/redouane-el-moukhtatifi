"""Introspect runtime capabilities without asking a language model to invent them."""

from agent import FOUNDER, NAME, VERSION
from agent.core.languages import tr
from agent.memory.sqlite import SQLiteStore
from agent.tools import Outcome, Tool, ToolManager


def register(manager: ToolManager, store: SQLiteStore):
    async def describe(args, lang):
        p = store.prefs()
        available = [
            tool.name
            for tool in manager.items.values()
            if tool.available
            and tool.owner not in p.disabled_agents
            and tool.name not in p.disabled_tools
        ]
        intro = tr(
            lang,
            f"مرحبًا! أنا **{NAME}**، وكيل ذكاء اصطناعي من تطوير {FOUNDER}.",
            f"سلام! أنا **{NAME}**، وكيل بالذكاء الاصطناعي طوّرني {FOUNDER}.",
            f"Hello! I’m **{NAME}**, an AI agent developed by {FOUNDER}.",
            f"Bonjour ! Je suis **{NAME}**, un agent IA développé par {FOUNDER}.",
            f"¡Hola! Soy **{NAME}**, un agente de IA desarrollado por {FOUNDER}.",
        )
        status = tr(
            lang,
            "الأدوات المفعّلة",
            "الأدوات اللي خدامة",
            "Enabled tools",
            "Outils activés",
            "Herramientas activas",
        )
        example = tr(lang, "جرّب مثلًا", "جرّب مثلا", "Try", "Essayez", "Prueba")
        permission = tr(
            lang,
            "سأطلب إذنك قبل أي إجراء حساس.",
            "غادي نطلب الإذن ديالك قبل أي إجراء حساس.",
            "I will ask before sensitive actions.",
            "Je demanderai votre accord avant toute action sensible.",
            "Pediré tu permiso antes de cualquier acción sensible.",
        )
        examples = [
            manager.items[k].example for k in ("calculate", "list_tasks", "list_files") if k in available
        ]
        body = f"{intro}\n\nv{VERSION} · {p.provider} · {p.model}\n{status}: **{len(available)}**\n\n"
        if examples:
            body += example + ":\n" + "\n".join(f"- `{cmd}`" for cmd in examples) + "\n\n"
        return Outcome(body + permission, "queried")

    manager.add(
        Tool(
            "identity",
            "هوية الوكيل",
            "brain",
            "عرض الإصدار والمحرّك المحدّد وعدد الأدوات المفعّلة.",
            "/help",
            "local",
            lambda s, lang: {"scope": "capabilities"},
            describe,
        )
    )
