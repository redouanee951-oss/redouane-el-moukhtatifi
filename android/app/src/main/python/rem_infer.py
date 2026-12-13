"""Network-free ChatProvider backed by the NDK library shipped with this APK."""

import asyncio
import ctypes as c
import os
import re
from pathlib import Path

from rem_download import Downloads

from agent.core import Problem

# These fixed encoders are intentionally not a Jinja runtime. Never execute metadata
# or special role delimiters supplied by the user, documents or external services.
_CONTROL = re.compile(
    r"<\||</?s>|\[/?(?:INST|SYSTEM_PROMPT|TOOL_CALLS|AVAILABLE_TOOLS|TOOL_RESULTS)\]|</?(?:ifm\|)?think(?:_faster|_fast)?>",
    re.I,
)


def _content(text: str):
    return _CONTROL.sub(lambda m: m[0].replace("<", "＜").replace("[", "［"), text).replace("\0", " ")


def format_chat(style, messages, *, last_only=False):
    system = ""
    body = []
    for index, message in enumerate(messages):
        role = message["role"]
        content = _content(message["content"])
        if role == "system" and index == 0:
            system = content
            continue
        if role not in ("user", "assistant"):
            raise Problem("model_invalid", 422)
        if last_only and index < len(messages) - 1:
            continue
        if body and body[-1][0] == role:
            body[-1] = (role, body[-1][1] + "\n\n" + content)
        elif body or role == "user":
            body.append((role,content))
    if not body or body[-1][0] != "user":
        raise Problem("model_invalid", 422)
    if system and style in ("mistral", "phi3"):
        body[0] = ("user", system + "\n\n" + body[0][1])
    elif system:
        body.insert(0,("system", system + (" /no_think" if style == "smol3" else "")))
    if style in {"chatml", "qwen3", "smol3"}:
        chat = "".join(f"<|im_start|>{r}\n{t}<|im_end|>\n" for r,t in body) + "<|im_start|>assistant\n"
        if style != "chatml":
            chat += "<think>\n\n</think>\n" + ("\n" if style == "qwen3" else "")
    elif style == "granite":
        chat = "".join(f"<|start_of_role|>{r}<|end_of_role|>{t}<|end_of_text|>\n" for r,t in body)
        chat += "<|start_of_role|>assistant<|end_of_role|>"
    elif style in {"phi", "phi3", "tiny", "olmo"}:
        end = {"tiny": "</s>", "olmo": "", "phi": "<|end|>", "phi3": "<|end|>"}[style]
        chat = "".join(
            f"<|{r}|>\n{t}" + ("<|endoftext|>" if style == "olmo" and r == "assistant" else end) + "\n"
            for r,t in body
        ) + "<|assistant|>\n"
    elif style in {"mistral", "ministral"}:
        space = " " if style == "mistral" else ""
        parts = []
        for role, t in body:
            if role == "system":
                parts.append(f"[SYSTEM_PROMPT]{t}[/SYSTEM_PROMPT]")
            elif role == "user":
                parts.append(f"[INST]{space}{t}{space}[/INST]")
            else:
                parts.append(t + "</s>")
        chat = "".join(parts)
    elif style == "jais":
        chat = "".join(f"<|ifm|im_start|>{r}\n{t}<|ifm|im_end|>" for r,t in body)
        chat += "<|ifm|im_start|>assistant\n<ifm|think_faster>\n</ifm|think_faster>"
    else:
        raise Problem("model_format", 422)
    return chat.encode("utf-8")


def _load(path):
    try:
        engine = c.CDLL(path)
        engine.rem_job.argtypes = []
        engine.rem_job.restype = c.c_void_p
        for fn in (engine.rem_free, engine.rem_stop, engine.rem_count):
            fn.argtypes = [c.c_void_p]
            fn.restype = None
        engine.rem_count.restype = c.c_int
        engine.rem_infer.argtypes = [
            c.c_void_p, c.c_char_p, c.c_char_p, c.c_int, c.c_float,
            c.c_int, c.c_int, c.c_char_p, c.c_int,
        ]
        engine.rem_infer.restype = c.c_int
        return engine
    except (OSError, AttributeError) as err:
        raise Problem("model_engine", 503) from err


class PhoneModel:
    endpoint = "on-device"
    confirm = False  # This class never opens the network or reads API credentials.

    def __init__(self, storage: Downloads, device):
        self.storage = storage
        self.lock = asyncio.Lock()
        self.device = device
        self.active = None
        self.engine = None

    def _memory(self, field):
        try:
            return max(0, int(getattr(self.device,field)()))
        except Exception:
            # No Android services in the isolated binary test harness.
            return 0

    def capacity(self):
        return self._memory("totalMemory")

    def validate(self, key):
        return self.storage.validate(key)

    def describe(self, key):
        item = self.storage.pins.get(key)
        return {"name":item.name if item else key, "ready": bool(item and self.storage.ready(item)),
                "count":len(self.storage.pins)}

    def progress(self, task):
        if self.active and self.active[0] is task:
            return self.engine.rem_count(self.active[1])
        return None

    async def complete(self, prefs, messages, *, structured, budget):
        item = self.validate(prefs.device_model)
        async with self.lock:
            path = await self.storage.checked_file(item)
            # mmap pages weights on demand and Android reclaims background app cache automatically.
            # Only block when total RAM is smaller than the model or critically low (<150 MiB).
            total = self._memory("totalMemory")
            available = self._memory("freeMemory")
            if (total and total < item.size + 180 * 1024**2) or (available and available < 150 * 1024**2):
                raise Problem("model_ram_low", 409)
            if self.engine is None:
                directory = getattr(self.device, "nativeDirectory", None)
                library = Path(str(directory())) / "librem_infer.so" if directory else "librem_infer.so"
                self.engine = _load(str(library))
            engine = self.engine
            handle = engine.rem_job()
            if not handle:
                raise Problem("model_ram_low", 409)
            self.active = (asyncio.current_task(),handle)
            output = c.create_string_buffer(65536)
            threads = max(1,min(4,(os.cpu_count() or 2) - 1))
            def compute():
                for last_only in (False, True):
                    prompt = format_chat(item.prompt, messages, last_only=last_only)
                    if len(prompt)>131072:
                        n = -3
                    else:
                        n = engine.rem_infer(handle,os.fsencode(path),prompt,len(prompt),
                            0.0 if structured else prefs.temperature, min(budget,768),threads,output,len(output))
                    # Retry without earlier context only. Never truncate a user's actual request.
                    if n != -3 or len(messages) <= 2:
                        break
                return n

            # ctypes.CDLL releases the GIL. Shield the worker so cancellation cannot
            # free its handle, file or output buffer before native decoding has exited.
            worker = asyncio.create_task(asyncio.to_thread(compute))
            def release(_task):
                if self.active and self.active[1] == handle:
                    self.active = None
                engine.rem_free(handle)

            try:
                async with asyncio.timeout(105 if budget <= 16 else 360):
                    n = await asyncio.shield(worker)
            except (TimeoutError, asyncio.CancelledError) as exc:
                engine.rem_stop(handle)
                if isinstance(exc, TimeoutError):
                    raise Problem("model_timeout",504) from exc
                raise
            finally:
                if worker.done():
                    release(worker)
                else:
                    worker.add_done_callback(release)
            if n < 0:
                raise Problem({-1:"cancelled",-2:"model_format",-3:"model_context_limit",
                               -5:"model_ram_low"}.get(n,"model_compute"),422)
            # Only return complete UTF-8 characters. The budget can end mid-codepoint.
            text = output.raw[:n].decode("utf-8",errors="ignore")
            text = re.sub(r"<ifm\|think(?:_fast|_faster)?>.*?(?:</ifm\|think(?:_fast|_faster)?>|$)","",text,flags=re.S)
            return text.split("<|im_end|>")[0].strip()
