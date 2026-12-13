"""Build the agent (same model and tools as Session 01). Its system prompt comes from Langfuse Prompt Management.

The agent is built once; the prompt is read for every run (`run_context`), so moving the `production` label to
another version changes what the running service answers with, without a redeploy.
https://langfuse.com/docs/prompt-management/features/prompt-version-control
"""
import time
from dataclasses import dataclass

from langchain.agents import create_agent
from langchain.agents.middleware import ModelRequest, ToolCallLimitMiddleware, dynamic_prompt
from langchain.chat_models import init_chat_model
from langchain_core.messages import AIMessage, ToolMessage
from langfuse import get_client
from langfuse.model import PromptClient
from langgraph.checkpoint.base import BaseCheckpointSaver

from research_assistant.agent.tools import calculate, web_search
from research_assistant.core.config import Settings


def load_prompt(settings: Settings) -> PromptClient:
    """The prompt version that carries PROMPT_LABEL (or exactly PROMPT_VERSION, for the eval gate).

    The SDK caches it for PROMPT_CACHE_TTL_S and refreshes it in the background, so this is cheap on every run.
    No fallback text: without the prompt the service must not answer (it would run an unknown version).
    """
    by = {"version": settings.prompt_version} if settings.prompt_version else {"label": settings.prompt_label}
    return get_client().get_prompt(settings.prompt_name, **by, cache_ttl_seconds=settings.prompt_cache_ttl_s)


def prompt_label(prompt: PromptClient) -> str:
    return f"{prompt.name} v{prompt.version}"


@dataclass
class RunContext:
    system_prompt: str  # the text of the prompt version this run uses


@dynamic_prompt
def system_prompt(request: ModelRequest) -> str:
    return request.runtime.context.system_prompt


def build_agent(settings: Settings, checkpointer: BaseCheckpointSaver | None = None, tools: list | None = None):
    """With a checkpointer, the agent keeps each conversation under its thread_id (the API's session_id).
    `tools` replaces the real tools (the eval gate replays recorded search results)."""
    model = init_chat_model(settings.model, api_key=settings.openai_api_key.get_secret_value(),
                            base_url=settings.openai_base_url,          # Session 08: None = api.openai.com
                            reasoning_effort=settings.reasoning_effort,  # Session 08: None = the model's default
                            timeout=settings.model_timeout_s, max_retries=2)  # Session 08: a stalled call is retried
    middleware = [system_prompt]
    if settings.max_searches:  # Session 08: extra searches are refused; the model answers with what it has
        middleware.append(ToolCallLimitMiddleware(tool_name="web_search", run_limit=settings.max_searches))
    return create_agent(model=model, tools=tools or [web_search, calculate], middleware=middleware,
                        context_schema=RunContext, checkpointer=checkpointer)


def ask(question: str, settings: Settings) -> dict:
    """Session 01 CLI path: one blocking run, then the answer with tokens and cost from the provider's metadata."""
    started = time.monotonic()
    prompt = load_prompt(settings)
    result = build_agent(settings).invoke({"messages": [{"role": "user", "content": question}]},
                                          context=RunContext(prompt.prompt))
    latency_s = time.monotonic() - started

    ai = [m for m in result["messages"] if isinstance(m, AIMessage)]
    tools = [m.name for m in result["messages"] if isinstance(m, ToolMessage)]
    input_tokens = sum((m.usage_metadata or {}).get("input_tokens", 0) for m in ai)
    output_tokens = sum((m.usage_metadata or {}).get("output_tokens", 0) for m in ai)
    cost = (input_tokens * settings.price_input_per_mtok + output_tokens * settings.price_output_per_mtok) / 1e6
    return {
        "answer": ai[-1].text,
        "served_model": ai[-1].response_metadata.get("model_name"),
        "prompt": prompt_label(prompt),
        "metrics": {
            "latency_s": round(latency_s, 1),
            "model_calls": len(ai),
            "tool_calls": tools,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cost_usd": round(cost, 5),
        },
    }
