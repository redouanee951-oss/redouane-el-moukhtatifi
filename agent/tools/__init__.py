"""Typed tool registry. A plan is data, never a command line or a capability."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from agent.agents import AGENTS
from agent.core import Problem
from agent.core.models import Preferences, Step

# These operations require an inference provider, not an executable tool.
INFERENCE = {"reply": "brain", "code": "code", "plan": "planner", "delegate": "planner"}


@dataclass(frozen=True)
class Outcome:
    text: str
    check: str
    evidence: tuple[str, str] | None = None
    error: str | None = None


@dataclass(frozen=True)
class Tool:
    name: str
    label: str
    owner: str
    description: str
    example: str
    risk: str
    prepare: Callable[[Step, str], dict]
    execute: Callable[[dict, str], Awaitable[Outcome]]
    available: bool = True

    def public(self):
        return {
            k: getattr(self, k)
            for k in ("name", "label", "owner", "description", "example", "risk", "available")
        }


class ToolManager:
    def __init__(self):
        self.items: dict[str, Tool] = {}

    def add(self, *tools: Tool):
        for tool in tools:
            if tool.name in self.items or tool.name in INFERENCE or tool.owner not in AGENTS:
                raise ValueError(f"Invalid registration: {tool.name}")
            self.items[tool.name] = tool

    def validate(self, prefs: Preferences):
        if (
            set(prefs.disabled_agents) - {k for k, v in AGENTS.items() if not v[2]}
            or (set(prefs.disabled_tools) | set(prefs.confirm_tools)) - self.items.keys()
        ):
            raise Problem("invalid_policy", 422)

    def authorize(self, name: str, prefs: Preferences):
        if name in INFERENCE:
            owner = INFERENCE[name]
        elif name in self.items:
            owner = self.items[name].owner
            if not self.items[name].available:
                raise Problem("sandbox_unavailable" if name == "test_code" else "tool_unavailable", 403)
        else:
            raise Problem("unknown_tool", 422)
        if owner in prefs.disabled_agents or name in prefs.disabled_tools:
            raise Problem("disabled", 403)

    def needs_approval(self, name: str, prefs: Preferences):
        return self.items[name].risk != "local" or name in prefs.confirm_tools
