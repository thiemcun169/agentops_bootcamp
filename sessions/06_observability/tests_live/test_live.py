"""Live smoke test: the real model and Tavily, a few fixed questions. Costs tokens (about $0.002 per question).

Kept outside tests/ on purpose: tests/conftest.py replaces the keys with placeholders, these tests need the real ones
from .env. Marked `live`, so a plain `uv run pytest` never runs them. Run on purpose:
    uv run pytest tests_live -m live -v
The checks are conditions, not exact text: the model words its answer differently on every run.
"""
import time

import pytest
from langchain_core.messages import AIMessage, ToolMessage
from pydantic import ValidationError

from research_assistant.agent.agent import RunContext, build_agent, load_prompt
from research_assistant.core.config import Settings
from research_assistant.core.langfuse import init_langfuse

pytestmark = pytest.mark.live


@pytest.fixture(scope="module")
def agent():
    try:
        settings = Settings()  # reads OPENAI_API_KEY, TAVILY_API_KEY and MODEL from the environment or .env
    except ValidationError:
        pytest.skip("live tests need OPENAI_API_KEY and TAVILY_API_KEY (in .env or the environment)")
    if not settings.langfuse_public_key.get_secret_value():
        pytest.skip("live tests need the Langfuse keys: the prompt comes from Langfuse (Session 06)")
    init_langfuse(settings)
    return build_agent(settings), RunContext(load_prompt(settings).prompt)


def ask(agent, question: str) -> dict:
    started = time.monotonic()
    graph, context = agent
    messages = graph.invoke({"messages": [{"role": "user", "content": question}]}, context=context)["messages"]
    return {"answer": messages[-1].text, "seconds": time.monotonic() - started,
            "tools": [m.name for m in messages if isinstance(m, ToolMessage)],
            "model_calls": sum(isinstance(m, AIMessage) for m in messages)}


def test_arithmetic_uses_the_calculator(agent):
    out = ask(agent, "Use the calculator: an EV battery of 75 kWh charged at 11 kW, how many hours?")
    assert "calculate" in out["tools"]
    assert "6.8" in out["answer"] or "6,8" in out["answer"]
    assert out["model_calls"] <= 6 and out["seconds"] < 90


def test_research_answer_cites_a_source(agent):
    out = ask(agent, "What is a typical coefficient of performance (COP) of an air-source heat pump?")
    assert "web_search" in out["tools"]
    assert "http" in out["answer"]  # the system prompt asks for sources
    assert out["model_calls"] <= 8 and out["seconds"] < 90
