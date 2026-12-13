"""Contracts shared by the HTTP layer, planner and persistence adapters."""

import re
import unicodedata
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints, field_validator

Language = Literal["auto", "ar", "ary", "en", "fr", "es"]
Provider = Literal[
    "offline",
    "pollinations",
    "ollama",
    "openai",
    "device",
    "gemini",
    "anthropic",
    "deepseek",
    "mistral",
    "xai",
    "meta",
    "qwen",
    "cohere",
    "groq",
    "together",
    "openrouter",
    "huggingface",
    "perplexity",
    "cerebras",
    "sambanova",
    "fireworks",
]
ModelName = Annotated[str, StringConstraints(pattern=r"^[~a-zA-Z0-9][a-zA-Z0-9_.:/@+-]{0,119}$")]
UID = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{32}$")]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=140)]
Status = Literal["queued", "running", "waiting", "succeeded", "failed", "cancelled"]
FINAL = {"succeeded", "failed", "cancelled"}
EXTENSIONS = (
    "txt",
    "md",
    "json",
    "csv",
    "tsv",
    "py",
    "js",
    "ts",
    "html",
    "css",
    "yml",
    "yaml",
    "xml",
    "toml",
    "log",
    "sql",
    "rs",
    "go",
    "java",
    "c",
    "cpp",
    "sh",
    "png",
    "jpg",
    "jpeg",
    "webp",
    "gif",
    "svg",
    "pdf",
    "docx",
    "xlsx",
    "pptx",
    "mp3",
    "wav",
    "mp4",
    "zip",
)
MAX_FILE = 50 * 1024 * 1024


def validate_path(path: str) -> str:
    """Portable logical paths, never operating-system paths."""
    path = unicodedata.normalize("NFC", path.strip())
    parts = path.split("/")
    if (
        len(parts) > 8
        or len(path) > 200
        or "." not in parts[-1]
        or parts[-1].rsplit(".", 1)[-1].lower() not in EXTENSIONS
    ):
        raise ValueError("Unsupported filename or extension")
    for part in parts:
        if re.fullmatch(r"(?:con|prn|aux|nul|com[1-9]|lpt[1-9])", part.split(".")[0], re.I):
            raise ValueError("Reserved path component")
        if not re.fullmatch(r"[\w-][\w .+()-]{0,79}", part) or part.endswith((".", " ")):
            raise ValueError("Invalid path component")
    return path


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class Preferences(Strict):
    provider: Provider = "ollama"
    ollama_model: ModelName = "qwen2.5:0.5b"
    openai_model: ModelName = "gpt-4o-mini"
    device_model: ModelName = "qwen25-05"
    provider_models: dict[str, ModelName] = Field(default_factory=dict)
    fallback_provider: Literal[
        "",
        "pollinations",
        "ollama",
        "device",
        "openai",
        "gemini",
        "anthropic",
        "deepseek",
        "mistral",
        "xai",
        "meta",
        "qwen",
        "cohere",
        "groq",
        "together",
        "openrouter",
        "huggingface",
        "perplexity",
        "cerebras",
        "sambanova",
        "fireworks",
    ] = ""
    temperature: float = Field(default=0.3, ge=0, le=1.5, allow_inf_nan=False)
    max_tokens: int = Field(default=768, ge=64, le=32768)
    language: Language = "auto"
    recall_memory: bool = True
    disabled_agents: list[str] = Field(default_factory=list, max_length=10)
    disabled_tools: list[str] = Field(default_factory=list, max_length=64)
    confirm_tools: list[str] = Field(default_factory=list, max_length=64)

    @property
    def model(self) -> str:
        if self.provider == "ollama":
            return self.ollama_model
        if self.provider == "openai":
            return self.openai_model
        if self.provider == "device":
            return self.device_model
        if self.provider == "offline":
            return "local-tools"
        if self.provider in self.provider_models:
            return self.provider_models[self.provider]
        from agent.providers.registry import PROVIDER_MAP

        spec = PROVIDER_MAP.get(self.provider)
        return spec.models[0].id if spec and spec.models else self.openai_model


class KeyInput(Strict):
    key: SecretStr = Field(min_length=6, max_length=1024)

    @field_validator("key")
    @classmethod
    def safe_header(cls, value: SecretStr):
        if not re.fullmatch(r"[\x21-\x7e]+", value.get_secret_value()):
            raise ValueError("Invalid key")
        return value


class FileInput(Strict):
    path: str
    content: str = Field(min_length=1, max_length=MAX_FILE)
    _path = field_validator("path")(validate_path)

    @field_validator("content")
    @classmethod
    def is_text(cls, v: str) -> str:
        if "\0" in v or len(v.encode()) > MAX_FILE or not v.strip():
            raise ValueError("Only non-empty UTF-8 text, up to 50 MB")
        return v


class FileSave(FileInput):
    # To replace content the client must return the current digest.
    revision: str | None = Field(None, pattern=r"^[0-9a-f]{64}$")


class FileMove(Strict):
    path: str
    destination: str
    revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    _path = field_validator("path", "destination")(validate_path)


class MemoryInput(Strict):
    kind: Literal["fact", "preference"] = "fact"
    title: Title
    content: str = Field(min_length=1, max_length=4000)

    @field_validator("content")
    @classmethod
    def not_blank(cls, v: str):
        if not v.strip():
            raise ValueError("Empty content")
        return v.strip()


class TaskInput(Strict):
    title: Title
    details: str = Field("", max_length=4000)
    status: Literal["todo", "doing", "done"] = "todo"
    priority: Literal["low", "normal", "high"] = "normal"


class TitleInput(Strict):
    title: Title


class ChatInput(Strict):
    conversation_id: UID | None = None
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200000)]
    mode: Literal[
        "auto",
        "chat",
        "delegate",
        "search",
        "code",
        "plan",
        "summarize",
        "analyze_text",
        "calculate",
        "analyze_code",
        "test_code",
        "report",
        "create_task",
        "remember",
        "write_file",
    ] = "auto"
    attachment: FileInput | None = None
    task_id: UID | None = None


class Decision(Strict):
    challenge: UID
    allow: bool = Field(strict=True)


class Step(Strict):
    tool: str
    text: str = ""
    target: str = ""
    previous: bool = False
    status: Literal["pending", "running", "waiting", "done", "failed", "cancelled"] = "pending"
    output: str = ""
    verification: str = ""


class Run(Strict):
    id: UID
    conversation_id: UID
    lang: Language
    provider: Provider
    model: str
    status: Status = "queued"
    steps: list[Step]
    cursor: int = 0
    challenge: UID | None = None
    expires: int = 0
    preview: dict | None = None
    message: str = ""
    error: str | None = None
    task_id: UID | None = None


class ArchiveMessage(Strict):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=150000)


class ArchiveChat(TitleInput):
    messages: list[ArchiveMessage] = Field(max_length=5000)


class Archive(Strict):
    version: Literal[1]
    memories: list[MemoryInput] = Field(max_length=3000)
    tasks: list[TaskInput] = Field(max_length=3000)
    files: list[FileInput] = Field(max_length=500)
    conversations: list[ArchiveChat] = Field(max_length=1000)
