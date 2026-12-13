"""Eval gate: run the regression dataset on one prompt version and compare every case with the approved baseline.
A case that passed in the baseline and fails now blocks the merge or the release (RegressionError).

    uv run python evals/gate.py                       # the version under the `production` label (code PRs)
    PROMPT_VERSION=4 uv run python evals/gate.py      # a candidate version written in Langfuse (prompt release)
    PROMPT_VERSION=4 uv run python evals/gate.py --approve   # after reviewing a run: save it as the new baseline

The baseline pins what the comparison depends on: the dataset version, the evaluators, the run it came from.
In CI the same file runs inside langfuse/experiment-action, which calls `experiment(context)`.
https://langfuse.com/docs/evaluation/experiments/experiments-ci-cd
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from langchain.tools import tool
from langchain_core.messages import AIMessage, ToolMessage
from langfuse import RegressionError, RunnerContext, get_client, propagate_attributes
from langfuse.langchain import CallbackHandler

from research_assistant.agent.agent import RunContext, build_agent, load_prompt, prompt_label
from research_assistant.agent.tools import calculate, web_search
from research_assistant.core.config import get_settings
from research_assistant.core.langfuse import init_langfuse
from research_assistant.evaluators import CHECKS, EVALUATORS_VERSION, case_passed, pass_rate

DATASET = "research-assistant-cases"
BASELINE = Path(__file__).with_name("approved-baseline.json")


def make_task(settings, prompt):
    agent_tools = {}

    def task(*, item, **kwargs) -> dict:
        """One case: the agent with this prompt version; web_search replays the results recorded for this case."""
        recorded = item.metadata["search_results"]

        @tool("web_search", description=web_search.description)
        def replay_search(query: str) -> list[dict]:
            return recorded  # every query gets the recorded page: a red build means the agent changed, not the web

        agent = build_agent(settings, tools=[replay_search, calculate])
        with propagate_attributes(prompt=prompt):  # every generation is linked to the prompt version
            result = agent.invoke({"messages": [{"role": "user", "content": item.input["question"]}]},
                                  {"recursion_limit": 20, "callbacks": [CallbackHandler()]},
                                  context=RunContext(prompt.prompt))
        messages = result["messages"]
        return {"answer": [m for m in messages if isinstance(m, AIMessage)][-1].text,
                "tools": [m.name for m in messages if isinstance(m, ToolMessage)]}
    return task


def verdicts(result, items) -> dict[str, bool]:
    """case id -> passed. A case whose task or evaluators crashed has no case_passed score: it counts as failed."""
    out = {item.id: False for item in items}
    for r in result.item_results:
        scores = {e.name: e.value for e in r.evaluations}
        out[r.item.id] = scores.get("case_passed") == 1
    return out


def experiment(context: RunnerContext):
    settings = get_settings()
    prompt = load_prompt(settings)
    approved = json.loads(BASELINE.read_text()) if BASELINE.exists() else {}
    approving = "--approve" in sys.argv  # a person replaces the baseline: compare, report, never block
    if approved and approved["evaluators"] != EVALUATORS_VERSION and not approving:
        raise RuntimeError(f"evaluators.py changed ({approved['evaluators']} -> {EVALUATORS_VERSION}): the baseline "
                           "was scored by other checks. Run `gate.py --approve`, review it and commit it in this PR.")
    result = context.run_experiment(
        name="regression-gate", run_name=f"{prompt_label(prompt)} gate {datetime.now(timezone.utc):%m-%d %H:%M}",
        task=make_task(settings, prompt), evaluators=[*CHECKS, case_passed], run_evaluators=[pass_rate],
        max_concurrency=8, metadata={"prompt": prompt_label(prompt), "model": settings.model,
                                     "evaluators": EVALUATORS_VERSION})

    cases = approved.get("cases", {})
    current = verdicts(result, context.data)
    newly_failing = sorted(c for c, ok in cases.items() if ok and current.get(c) is False)
    missing = sorted(set(cases) - set(current))  # a case deleted from the dataset must not pass silently
    for case_id, ok in sorted(current.items()):
        was = cases.get(case_id)
        mark = "NEW" if was is None else ("REGRESSION" if was and not ok else ("FIXED" if ok and not was else ""))
        print(f"{'PASS' if ok else 'FAIL'}  {case_id:30} baseline={'-' if was is None else ('PASS' if was else 'FAIL')}"
              f"  {mark}")
    print(f"{prompt_label(prompt)}: pass_rate {sum(current.values())}/{len(current)} · newly failing "
          f"{len(newly_failing)} · missing {len(missing)}\n{result.experiment_url}")
    if (newly_failing or missing) and not approving:
        raise RegressionError(result=result, metric="newly_failing_cases", value=len(newly_failing) + len(missing),
                              threshold=0, message="cases that passed in the approved baseline now fail: "
                              + ", ".join(newly_failing + [f"{m} (missing)" for m in missing]))
    return result  # experiment-action renders the scores and item results of the returned experiment in the PR


if __name__ == "__main__":  # local run; in CI experiment-action builds the context and calls experiment()
    init_langfuse(get_settings())
    langfuse = get_client()
    approve = "--approve" in sys.argv
    pinned = None if approve or not BASELINE.exists() else json.loads(BASELINE.read_text())["dataset_version"]
    version = datetime.now(timezone.utc).replace(microsecond=0) if approve else (
        datetime.fromisoformat(pinned) if pinned else None)
    items = langfuse.get_dataset(DATASET, version=version).items  # the items as they were at that time
    try:
        result = experiment(RunnerContext(client=langfuse, data=items, dataset_version=version))
    except RegressionError as exc:
        print(f"GATE FAILED: {exc}")
        sys.exit(1)
    finally:
        langfuse.flush()
    if approve:  # a person decides when a run becomes the baseline, never the CI job
        BASELINE.write_text(json.dumps({
            "dataset": DATASET, "dataset_version": version.isoformat().replace("+00:00", "Z"),
            "evaluators": EVALUATORS_VERSION, "prompt": prompt_label(load_prompt(get_settings())),
            "source_run": result.experiment_url, "cases": verdicts(result, items)}, indent=2) + "\n")
        print(f"saved {BASELINE.name}")
    print("GATE PASSED")
