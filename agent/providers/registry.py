"""Unified registry of AI providers, protocols, endpoints, and model capabilities."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelSpec:
    id: str
    name: str
    capabilities: tuple[str, ...] = ("chat",)
    free: bool = False
    context: int = 32768


@dataclass(frozen=True)
class ProviderSpec:
    id: str
    name: str
    protocol: str  # "ollama" | "device" | "openai" | "anthropic" | "cohere"
    endpoint: str
    needs_key: bool
    local: bool = False
    models: tuple[ModelSpec, ...] = ()
    docs: str = ""


PROVIDERS: tuple[ProviderSpec, ...] = (
    ProviderSpec(
        id="pollinations",
        name="سحابة مجانية · بلا مفتاح (Pollinations)",
        protocol="pollinations",
        endpoint="https://text.pollinations.ai",
        needs_key=False,
        local=False,
        models=(
            ModelSpec("openai-fast", "GPT-6 Luna Fast (مجاني · بلا مفتاح)", ("chat", "code"), free=True, context=128000),
            ModelSpec("openai", "GPT-6 Luna (مجاني · بلا مفتاح)", ("chat", "code"), free=True, context=128000),
        ),
    ),
    ProviderSpec(
        id="ollama",
        name="Ollama (محلي)",
        protocol="ollama",
        endpoint="http://127.0.0.1:11434",
        needs_key=False,
        local=True,
        models=(
            ModelSpec("qwen2.5:0.5b", "Qwen 2.5 0.5B", ("chat", "code"), free=True, context=32768),
            ModelSpec("qwen2.5:7b", "Qwen 2.5 7B", ("chat", "code", "files"), free=True, context=32768),
            ModelSpec("llama3.2:3b", "Llama 3.2 3B", ("chat", "code"), free=True, context=131072),
            ModelSpec("deepseek-r1:8b", "DeepSeek R1 8B", ("chat", "code"), free=True, context=65536),
            ModelSpec("mistral:7b", "Mistral 7B", ("chat", "code"), free=True, context=32768),
        ),
    ),
    ProviderSpec(
        id="openai",
        name="OpenAI GPT",
        protocol="openai",
        endpoint="https://api.openai.com/v1",
        needs_key=True,
        models=(
            ModelSpec("gpt-4o-mini", "GPT-4o mini", ("chat", "vision", "files", "code"), context=128000),
            ModelSpec("gpt-4o", "GPT-4o", ("chat", "vision", "files", "audio", "code"), context=128000),
            ModelSpec("gpt-4.1", "GPT-4.1", ("chat", "vision", "files", "code"), context=1047576),
            ModelSpec("gpt-4.1-mini", "GPT-4.1 mini", ("chat", "vision", "files", "code"), context=1047576),
            ModelSpec("o3-mini", "o3-mini", ("chat", "code"), context=200000),
        ),
    ),
    ProviderSpec(
        id="gemini",
        name="Google Gemini",
        protocol="openai",
        endpoint="https://generativelanguage.googleapis.com/v1beta/openai",
        needs_key=True,
        models=(
            ModelSpec("gemini-2.5-flash", "Gemini 2.5 Flash", ("chat", "vision", "files", "audio", "code"), free=True, context=1048576),
            ModelSpec("gemini-2.5-pro", "Gemini 2.5 Pro", ("chat", "vision", "files", "audio", "code"), context=1048576),
            ModelSpec("gemini-2.0-flash", "Gemini 2.0 Flash", ("chat", "vision", "files", "audio", "code"), free=True, context=1048576),
        ),
    ),
    ProviderSpec(
        id="anthropic",
        name="Anthropic Claude",
        protocol="anthropic",
        endpoint="https://api.anthropic.com/v1",
        needs_key=True,
        models=(
            ModelSpec("claude-sonnet-4-20250514", "Claude Sonnet 4", ("chat", "vision", "files", "code"), context=200000),
            ModelSpec("claude-3-7-sonnet-latest", "Claude 3.7 Sonnet", ("chat", "vision", "files", "code"), context=200000),
            ModelSpec("claude-3-5-haiku-latest", "Claude 3.5 Haiku", ("chat", "vision", "files", "code"), context=200000),
        ),
    ),
    ProviderSpec(
        id="deepseek",
        name="DeepSeek",
        protocol="openai",
        endpoint="https://api.deepseek.com/v1",
        needs_key=True,
        models=(
            ModelSpec("deepseek-chat", "DeepSeek V3", ("chat", "code", "files"), context=65536),
            ModelSpec("deepseek-reasoner", "DeepSeek R1", ("chat", "code"), context=65536),
        ),
    ),
    ProviderSpec(
        id="mistral",
        name="Mistral AI",
        protocol="openai",
        endpoint="https://api.mistral.ai/v1",
        needs_key=True,
        models=(
            ModelSpec("mistral-small-latest", "Mistral Small", ("chat", "code", "files"), free=True, context=128000),
            ModelSpec("mistral-large-latest", "Mistral Large", ("chat", "code", "files"), context=128000),
            ModelSpec("codestral-latest", "Codestral", ("chat", "code"), context=256000),
            ModelSpec("pixtral-large-latest", "Pixtral Large", ("chat", "vision"), context=128000),
        ),
    ),
    ProviderSpec(
        id="xai",
        name="xAI Grok",
        protocol="openai",
        endpoint="https://api.x.ai/v1",
        needs_key=True,
        models=(
            ModelSpec("grok-3-mini", "Grok 3 Mini", ("chat", "code"), context=131072),
            ModelSpec("grok-3", "Grok 3", ("chat", "code", "files"), context=131072),
            ModelSpec("grok-2-vision-1212", "Grok 2 Vision", ("chat", "vision"), context=32768),
        ),
    ),
    ProviderSpec(
        id="meta",
        name="Meta Llama",
        protocol="openai",
        endpoint="https://api.llama.com/compat/v1",
        needs_key=True,
        models=(
            ModelSpec("Llama-4-Scout-17B-16E-Instruct-FP8", "Llama 4 Scout", ("chat", "vision", "code"), context=131072),
            ModelSpec("Llama-4-Maverick-17B-128E-Instruct-FP8", "Llama 4 Maverick", ("chat", "vision", "code"), context=131072),
            ModelSpec("Llama-3.3-70B-Instruct", "Llama 3.3 70B", ("chat", "code"), context=128000),
        ),
    ),
    ProviderSpec(
        id="qwen",
        name="Qwen (DashScope)",
        protocol="openai",
        endpoint="https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
        needs_key=True,
        models=(
            ModelSpec("qwen-plus", "Qwen Plus", ("chat", "code", "files"), context=131072),
            ModelSpec("qwen-turbo", "Qwen Turbo", ("chat", "code"), context=1000000),
            ModelSpec("qwen-max", "Qwen Max", ("chat", "code", "files"), context=32768),
            ModelSpec("qwen2.5-coder-32b-instruct", "Qwen 2.5 Coder 32B", ("chat", "code"), context=131072),
        ),
    ),
    ProviderSpec(
        id="cohere",
        name="Cohere",
        protocol="cohere",
        endpoint="https://api.cohere.com/v2",
        needs_key=True,
        models=(
            ModelSpec("command-a-03-2025", "Command A", ("chat", "code", "files"), context=256000),
            ModelSpec("command-r-plus-08-2024", "Command R+", ("chat", "files"), context=128000),
            ModelSpec("command-r7b-12-2024", "Command R 7B", ("chat", "code"), free=True, context=128000),
        ),
    ),
    ProviderSpec(
        id="groq",
        name="Groq",
        protocol="openai",
        endpoint="https://api.groq.com/openai/v1",
        needs_key=True,
        models=(
            ModelSpec("llama-3.3-70b-versatile", "Llama 3.3 70B", ("chat", "code"), free=True, context=128000),
            ModelSpec("llama-3.1-8b-instant", "Llama 3.1 8B Instant", ("chat", "code"), free=True, context=128000),
            ModelSpec("qwen-qwq-32b", "Qwen QwQ 32B", ("chat", "code"), free=True, context=131072),
        ),
    ),
    ProviderSpec(
        id="together",
        name="Together AI",
        protocol="openai",
        endpoint="https://api.together.xyz/v1",
        needs_key=True,
        models=(
            ModelSpec("meta-llama/Llama-3.3-70B-Instruct-Turbo", "Llama 3.3 70B Turbo", ("chat", "code"), context=131072),
            ModelSpec("deepseek-ai/DeepSeek-V3", "DeepSeek V3", ("chat", "code"), context=65536),
            ModelSpec("Qwen/Qwen2.5-Coder-32B-Instruct", "Qwen 2.5 Coder 32B", ("chat", "code"), context=32768),
        ),
    ),
    ProviderSpec(
        id="openrouter",
        name="OpenRouter",
        protocol="openai",
        endpoint="https://openrouter.ai/api/v1",
        needs_key=True,
        models=(
            ModelSpec("qwen/qwen3-8b:free", "Qwen3 8B (:free)", ("chat", "code"), free=True, context=40960),
            ModelSpec("meta-llama/llama-3.3-70b-instruct:free", "Llama 3.3 70B (:free)", ("chat", "code"), free=True, context=131072),
            ModelSpec("google/gemma-3-27b-it:free", "Gemma 3 27B (:free)", ("chat", "vision"), free=True, context=96000),
            ModelSpec("anthropic/claude-sonnet-4", "Claude Sonnet 4", ("chat", "vision", "code"), context=200000),
        ),
    ),
    ProviderSpec(
        id="huggingface",
        name="Hugging Face",
        protocol="openai",
        endpoint="https://router.huggingface.co/v1",
        needs_key=True,
        models=(
            ModelSpec("Qwen/Qwen2.5-72B-Instruct", "Qwen 2.5 72B", ("chat", "code"), free=True, context=32768),
            ModelSpec("meta-llama/Llama-3.3-70B-Instruct", "Llama 3.3 70B", ("chat", "code"), free=True, context=128000),
            ModelSpec("mistralai/Mistral-Small-24B-Instruct-2501", "Mistral Small 24B", ("chat", "code"), free=True, context=32768),
        ),
    ),
    ProviderSpec(
        id="perplexity",
        name="Perplexity",
        protocol="openai",
        endpoint="https://api.perplexity.ai",
        needs_key=True,
        models=(
            ModelSpec("sonar", "Sonar", ("chat", "files"), context=127072),
            ModelSpec("sonar-pro", "Sonar Pro", ("chat", "files"), context=200000),
            ModelSpec("sonar-reasoning", "Sonar Reasoning", ("chat", "code"), context=127072),
        ),
    ),
    ProviderSpec(
        id="cerebras",
        name="Cerebras",
        protocol="openai",
        endpoint="https://api.cerebras.ai/v1",
        needs_key=True,
        models=(
            ModelSpec("llama-3.3-70b", "Llama 3.3 70B", ("chat", "code"), free=True, context=128000),
            ModelSpec("llama3.1-8b", "Llama 3.1 8B", ("chat", "code"), free=True, context=128000),
            ModelSpec("qwen-3-32b", "Qwen 3 32B", ("chat", "code"), free=True, context=65536),
        ),
    ),
    ProviderSpec(
        id="sambanova",
        name="SambaNova",
        protocol="openai",
        endpoint="https://api.sambanova.ai/v1",
        needs_key=True,
        models=(
            ModelSpec("Meta-Llama-3.3-70B-Instruct", "Llama 3.3 70B", ("chat", "code"), free=True, context=131072),
            ModelSpec("DeepSeek-R1-Distill-Llama-70B", "DeepSeek R1 70B", ("chat", "code"), free=True, context=131072),
            ModelSpec("Qwen2.5-Coder-32B-Instruct", "Qwen 2.5 Coder 32B", ("chat", "code"), free=True, context=16384),
        ),
    ),
    ProviderSpec(
        id="fireworks",
        name="Fireworks AI",
        protocol="openai",
        endpoint="https://api.fireworks.ai/inference/v1",
        needs_key=True,
        models=(
            ModelSpec("accounts/fireworks/models/llama-v3p3-70b-instruct", "Llama 3.3 70B", ("chat", "code"), context=131072),
            ModelSpec("accounts/fireworks/models/deepseek-v3", "DeepSeek V3", ("chat", "code"), context=131072),
            ModelSpec("accounts/fireworks/models/qwen2p5-coder-32b-instruct", "Qwen 2.5 Coder 32B", ("chat", "code"), context=32768),
        ),
    ),
)

PROVIDER_MAP: dict[str, ProviderSpec] = {p.id: p for p in PROVIDERS}
REMOTE_PROVIDER_IDS: tuple[str, ...] = tuple(p.id for p in PROVIDERS if not p.local)
