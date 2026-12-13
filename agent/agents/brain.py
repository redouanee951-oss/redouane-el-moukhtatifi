"""Cooperative, bounded agent runtime. State is durable; approvals are single-use.

All transitions below run on one ASGI event loop. There is no await between checking a
challenge, consuming it, and persisting the next state. Use one worker per data directory.
"""

import asyncio
import time
from pathlib import Path

from pydantic import ValidationError

from agent.agents import AGENTS, files, programming
from agent.agents.planner import Planner
from agent.agents.research import ResearchAgent
from agent.agents.verifier import Verifier
from agent.core import Problem
from agent.core.config import Config
from agent.core.keys import KeyManager
from agent.core.languages import detect, label
from agent.core.models import FINAL, ChatInput, Decision, Preferences, Run
from agent.core.security import CredentialStore, Vault, check_text, new_id
from agent.memory import MemoryManager
from agent.memory.sqlite import SQLiteStore
from agent.providers import JsonHTTP, ModelHub
from agent.tools import INFERENCE, Outcome, ToolManager, documents, identity, media, project
from agent.tools.calculator import calculator


def public_run(run: Run):
    # Do not expose stored intermediate buffers. Only the exact pending payload is shown.
    return run.model_dump(
        exclude={"message": True, "steps": {"__all__": {"text", "target", "output", "previous"}}}
    )


class Brain:
    def __init__(
        self,
        cfg: Config,
        root: Path,
        http: JsonHTTP | None = None,
        *,
        credentials: CredentialStore | None = None,
    ):
        self.cfg = cfg
        self.store = SQLiteStore(
            root,
            Preferences(
                provider=cfg.provider,
                ollama_model=cfg.ollama_model,
                openai_model=cfg.openai_model,
                language=cfg.language,
            ),
        )
        self.memory = MemoryManager(self.store)
        self.vault = credentials if credentials is not None else Vault(cfg, root)
        self.keys = KeyManager(root, legacy_vault=self.vault)
        http = http or JsonHTTP()
        self.models = ModelHub(cfg, self.vault, http, keys=self.keys)
        self.stream_buffers: dict[str, list[str]] = {}
        self.tools = ToolManager()
        self.tools.add(calculator)
        identity.register(self.tools, self.store)
        project.register(self.tools, self.store)
        documents.register(self.tools, self.store, self.memory)
        media.register(self.tools, self.models, self.keys)
        programming.register(self.tools, cfg.enable_sandbox)
        files.FileAgent(self.store).register(self.tools)
        ResearchAgent(cfg, http).register(self.tools)
        self.planner = Planner(self.tools)
        self.verifier = Verifier()
        self.jobs: dict[str, asyncio.Task] = {}
        self.slots = asyncio.Semaphore(3)

    def metadata(self):
        return {
            "preferences": self.store.prefs(),
            "demo": self.cfg.demo,
            "agents": [
                {"name": key, "label": v[0], "description": v[1], "required": v[2], "icon": v[3]}
                for key, v in AGENTS.items()
            ],
            "tools": [t.public() for t in self.tools.items.values()],
            "providers": {
                "ollama": self.cfg.ollama_url,
                "openai": self.cfg.openai_base_url,
                "key_source": self.vault.source(),
                "keyless": self.cfg.allow_keyless_openai,
                **self.models.local_status(self.store.prefs()),
            },
        }

    def expire(self):
        for run in self.store.waiting():
            if run.expires <= time.time():
                self._end(run, "cancelled", "expired")

    def submit(self, request: ChatInput):
        self.expire()
        if len(self.jobs) >= 8 or len(self.store.waiting()) >= 12:
            raise Problem("too_many_jobs", 429)
        check_text(request.message)
        if request.attachment:
            if request.attachment.content.startswith("data:image/"):
                check_text(request.attachment.path)
            else:
                check_text(request.attachment.path + "\n" + request.attachment.content)
        prefs = self.store.prefs()
        steps = self.planner.build(request, offline=prefs.provider == "offline")
        if any(s.tool == "delegate" for s in steps) and len(steps) != 1:
            raise Problem("invalid_plan", 422)
        # Use the actual prompt after a slash command, not the English command name.
        text = request.message
        if text.startswith("/"):
            text = steps[0].text
        lang = detect(text, prefs.language)
        run = Run(
            id=new_id(),
            conversation_id=request.conversation_id or new_id(),
            lang=lang,
            provider=prefs.provider,
            model=prefs.model,
            steps=steps,
            message=request.message,
            task_id=request.task_id,
        )
        self.store.start(
            run, request.attachment.path if request.attachment else None, not request.conversation_id
        )
        self.store.audit("plan.created", "ok", run.id)
        self._schedule(run)
        return public_run(run)

    def _schedule(self, run: Run, approved=None):
        job = asyncio.create_task(self._work(run, approved), name="run-" + run.id)
        self.jobs[run.id] = job

        def cleanup(finished):
            if self.jobs.get(run.id) is finished:
                self.jobs.pop(run.id, None)

        job.add_done_callback(cleanup)

    def decide(self, rid: str, decision: Decision):
        self.expire()
        run = self.store.run(rid)
        if run.status != "waiting" or run.challenge != decision.challenge or not run.preview:
            raise Problem("stale_approval", 409)
        approved = run.preview
        run.challenge = run.preview = None
        run.expires = 0
        if not decision.allow:
            self._end(run, "cancelled", "denied")
        else:
            run.status = "queued"
            run.steps[run.cursor].status = "pending"
            self.store.save_run(run)
            self.store.audit("approval.granted", "ok", rid)
            self._schedule(run, approved)
        return public_run(run)

    async def cancel(self, rid: str):
        run = self.store.run(rid)
        if run.status in FINAL:
            return public_run(run)
        if job := self.jobs.get(rid):
            job.cancel()
            await asyncio.gather(job, return_exceptions=True)
        run = self.store.run(rid)
        if run.status not in FINAL:
            self._end(run, "cancelled", "cancelled")
        return public_run(run)

    async def shutdown(self):
        for rid in list(self.jobs):
            await self.cancel(rid)

    def _prepare(self, run, step, prefs):
        name = step.tool
        self.tools.authorize(name, prefs)
        if step.previous:
            value = run.steps[run.cursor - 1].output
            if name == "write_file" and step.target.endswith(".py"):
                value = programming.extract_code(value)
            step = step.model_copy(update={"text": value})
        if name in INFERENCE:
            if prefs.provider != run.provider or prefs.model != run.model:
                raise Problem("provider_changed", 409)
            adapter = self.models.get(prefs)
            if hasattr(adapter, "key"):
                adapter.key()
            recall = prefs.recall_memory and "memory" not in prefs.disabled_agents
            history, facts = self.memory.context(run.conversation_id, run.message, recall)
            messages = self.planner.messages(step, run.lang, prefs, history, facts)
            args = {
                "endpoint": adapter.endpoint,
                "model": run.model,
                "messages": messages,
                "max_tokens": prefs.max_tokens,
                "temperature": prefs.temperature,
            }
            needs_ack = adapter.confirm
            risk = "model"
        else:
            tool = self.tools.items[name]
            args = tool.prepare(step, run.lang)
            needs_ack = self.tools.needs_approval(name, prefs)
            risk = tool.risk
        return args, {"tool": name, "risk": risk, "args": args} if needs_ack else None

    def _on_stream(self, run_id: str, piece: str):
        buf = self.stream_buffers.setdefault(run_id, [])
        buf.append(piece)

    def stream_text(self, run_id: str) -> str:
        buf = self.stream_buffers.get(run_id)
        return "".join(buf) if buf else ""

    async def _execute(self, run, step, args, prefs):
        if step.tool not in INFERENCE:
            return await self.tools.items[step.tool].execute(args, run.lang)
        delegation = step.tool == "delegate"
        self.stream_buffers.pop(run.id, None)
        on_chunk = None if (delegation or not getattr(prefs, "stream", False)) else (lambda piece: self._on_stream(run.id, piece))
        output = await self.models.generate(
            prefs, args["messages"], structured=delegation, on_chunk=on_chunk
        )
        if delegation:
            plan = self.planner.parse(output, prefs)
            run.steps.extend(plan)
            return Outcome(" → ".join(s.tool for s in plan), "schema")
        return Outcome(output, "response")

    async def _work(self, run, approved):
        try:
            async with self.slots:
                while run.cursor < len(run.steps):
                    prefs = self.store.prefs()
                    step = run.steps[run.cursor]
                    step.status = "running"
                    run.status = "running"
                    args, preview = self._prepare(run, step, prefs)
                    # Confirm the exact payload. Changes to file revisions or model context invalidate a grant.
                    if approved is not None and approved != preview:
                        raise Problem("approval_changed", 409)
                    if preview is not None and not approved:
                        run.status = step.status = "waiting"
                        run.preview = preview
                        run.challenge = new_id()
                        run.expires = int(time.time()) + 900
                        self.store.save_run(run)
                        self.store.audit("approval.required", "waiting", run.id)
                        return
                    approved = None
                    self.store.save_run(run)
                    self.store.audit("tool." + step.tool, "running", run.id)
                    outcome = await self._execute(run, step, args, prefs)
                    step.verification = self.verifier.review(outcome)
                    step.output = outcome.text
                    if outcome.error:
                        raise Problem(outcome.error, 422)
                    step.status = "done"
                    self.store.audit("tool." + step.tool, "ok", run.id)
                    run.cursor += 1
                    self.store.save_run(run)
                self._end(run, "succeeded")
        except asyncio.CancelledError:
            self._end(run, "cancelled", "cancelled")
            raise
        except Problem as exc:
            self._end(run, "failed", exc.code)
        except (ValidationError, ValueError, UnicodeError):
            self._end(run, "failed", "invalid_input")
        except Exception:
            # No raw exceptions: a vendor error, URL or request validation may contain customer data.
            self._end(run, "failed", "internal_error")

    def _end(self, run, status, error=None):
        self.stream_buffers.pop(run.id, None)
        run.status = status
        run.error = error
        parts = []
        for i, step in enumerate(run.steps):
            if not step.output or step.tool == "delegate":
                continue
            if (
                step.tool in {"read_file", "recall", "api_get"}
                and i + 1 < len(run.steps)
                and run.steps[i + 1].previous
                and run.steps[i + 1].status == "done"
            ):
                continue
            value = step.output
            if step.tool == "read_file":
                value = "```text\n" + value + "\n```"
            if len(run.steps) > 1 and len(value) > 20000:
                value = value[:20000] + "…"
            parts.append(value)
        answer = "\n\n".join(parts)
        if answer and status != "succeeded" and any(s.status == "done" for s in run.steps):
            answer = f"**{label(run.lang, 'partial')}**\n\n" + answer
        self.store.save_run(run, finish=True, answer=answer)
        self.store.audit("run." + (error or "complete"), status, run.id)
