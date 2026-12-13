"""Run the agent with the current settings on the Session 07 dataset, with live tools, as one Langfuse experiment.

    uv run python evals/experiment.py baseline
    REASONING_EFFORT=low uv run python evals/experiment.py effort-low

One run = one variant: the levers (REASONING_EFFORT, MAX_SEARCHES, SEARCH_CONTENT_CHARS, OPENAI_BASE_URL) come from
the environment (and MODEL_TIMEOUT_S) and are stored in the run's metadata. Every case becomes a trace with its latency, its cost (model
calls + searches) and the Session 07 check scores. Compare the runs in Langfuse (Datasets → the dataset → Runs) or
pull the numbers with evals/compare.py. Unlike the Session 07 gate, web_search is live: its time and credits are what
this session measures.
https://langfuse.com/docs/evaluation/experiments/experiments-via-sdk
"""
import sys

from langchain_core.messages import AIMessage, ToolMessage
from langfuse import get_client, propagate_attributes
from langfuse.langchain import CallbackHandler

from research_assistant.agent.agent import RunContext, build_agent, load_prompt, prompt_label
from research_assistant.core.config import get_settings
from research_assistant.core.langfuse import init_langfuse
from research_assistant.evaluators import CHECKS, case_passed, pass_rate

DATASET = "research-assistant-cases"  # created in Session 07 (evals/upload_dataset.py)


def levers(settings) -> dict:
    return {"reasoning_effort": settings.reasoning_effort, "max_searches": settings.max_searches,
            "search_content_chars": settings.search_content_chars, "model_timeout_s": settings.model_timeout_s, "gateway": settings.openai_base_url or "none"}


def main(run_name: str) -> None:
    settings = get_settings()
    init_langfuse(settings)
    langfuse = get_client()
    prompt = load_prompt(settings)
    agent = build_agent(settings)

    def task(*, item, **kwargs) -> dict:
        with propagate_attributes(prompt=prompt, tags=["session-08", run_name]):
            result = agent.invoke({"messages": [{"role": "user", "content": item.input["question"]}]},
                                  {"recursion_limit": 20, "callbacks": [CallbackHandler()]},
                                  context=RunContext(prompt.prompt))
        messages = result["messages"]
        return {"answer": [m for m in messages if isinstance(m, AIMessage)][-1].text,
                "tools": [m.name for m in messages if isinstance(m, ToolMessage)]}

    result = langfuse.get_dataset(DATASET).run_experiment(
        name=f"session-08 {run_name}", run_name=run_name, task=task,
        evaluators=[*CHECKS, case_passed], run_evaluators=[pass_rate],
        max_concurrency=4,  # same for every variant: latency depends on it
        metadata={"prompt": prompt_label(prompt), "model": settings.model, **levers(settings)})
    langfuse.flush()
    print(result.format())


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "baseline")
