# Session 07 — Continuous Evaluation with Langfuse

The agent API of Session 04 now answers real users. Today you measure its quality **all the time** and stop a bad
change **before** it reaches them, with one Langfuse project and one GitHub repository:

![The session as one loop](docs/images/lesson_map.png)

1. Every run is a **trace** in the environment `production`.
2. **Online evaluators** score each run as it arrives: a code check on every run, an LLM judge on half of them.
3. Each morning, **triage**: the runs scored false go to a review queue; a real failure becomes a **dataset case**.
4. An **experiment** runs the dataset on a candidate prompt and compares every case with the approved baseline.
5. The **release**: you write a prompt version in Langfuse, a GitHub workflow gates exactly that version, a reviewer
   approves, the `production` label moves. The service picks it up within a minute, no redeploy. Code changes go
   through a pull request with the same gate as a required check.

## What you do and what you learn

| # | You do | You learn | Rule to keep for production |
|---|---|---|---|
| [1](docs/01_traces_and_online_evaluators.md) | Run the service as production, send traffic, add two online evaluators | Environments, root observation, code evaluator vs LLM judge, rules and sampling | Score production on the root observation; judge only a sample |
| [2](docs/02_triage_and_dataset.md) | Queue the runs scored false, read them, turn a failure into a case | Error analysis, annotation queue, dataset item with criteria and a link to its trace | A production failure becomes a test case before it is fixed |
| [3](docs/03_experiment_and_baseline.md) | Run the dataset on prompt v1, approve it as baseline, test a candidate | Experiment, per-case comparison, run-to-run variance | A person approves the baseline; it pins dataset and evaluator versions |
| [4](docs/04_release_gate.md) | Release two Langfuse versions (one red, one green), approve, roll back; approve the new baseline in a PR | Eval gate in CI, required check, prompt labels, release approval | The prompt lives in Langfuse; a version goes live only after the gate; rollback = move the label |

## The files that matter today

| File | Part | What it is |
|---|---|---|
| `src/research_assistant/agent/agent.py` | 1 | `load_prompt()`: the version under `PROMPT_LABEL` (or `PROMPT_VERSION`), read for every run (cache 60 s). The prompt lives only in Langfuse: no file, no fallback |
| `src/research_assistant/api/routers/runs.py` | 1 | One trace per run; root observation `agent-run` = question in, answer and tools out |
| `evals/online/cites_sources.py` | 1 | The code evaluator you paste into Langfuse |
| `evals/review_queue.py` | 2 | Morning triage: runs scored false + a random sample → annotation queue `daily-review` |
| `evals/upload_dataset.py`, `evals/add_from_trace.py`, `evals/cases.jsonl` | 2 | The dataset: 16 designed cases, plus failures from production |
| `src/research_assistant/evaluators.py` | 3 | The code checks of the gate (`case_passed` = every check that applies passed) |
| `evals/gate.py`, `evals/approved-baseline.json` | 3–4 | The experiment and the per-case comparison with the reviewed baseline |
| `evals/prompt_release.py` | 4 | `promote --version N`: move `production`; `show`: where the labels are |
| `.github/workflows/prompt-release.yml` | 4 | Run by hand with a Langfuse version: gate → approval → label move |
| `.github/workflows/eval-gate.yml` | 4 | The gate on every code PR (required check `regression`) |

Everything else (`src/`, `static/`, `tests/`, `Dockerfile`, `compose.yaml`) is the Session 04 service. What changed:
the prompt comes from Langfuse instead of a file, each run is traced, the UI shows the prompt version and trace id of
each answer. **This folder is the answer key**: work in your own repository (this folder is its root).

## Follow the lab

| Step | Page | Time |
|---|---|---|
| 0 | [Setup: Langfuse project, keys, prompt v1, LLM connection](docs/00_setup.md) | before class |
| 1 | [Production traces and online evaluators](docs/01_traces_and_online_evaluators.md) | 0–15 |
| 2 | [Triage: review queue and dataset](docs/02_triage_and_dataset.md) | 15–27 |
| 3 | [Experiment: baseline and candidate](docs/03_experiment_and_baseline.md) | 27–40 |
| 4 | [Release: eval gate and prompt label](docs/04_release_gate.md) | 40–60 |
| + | [Go further](docs/05_go_further.md) · [Troubleshooting](docs/troubleshooting.md) | optional |

Outputs in the pages are real: the lab was run from scratch on a new Langfuse Cloud project (US region, Hobby plan)
and on the repository `thiemcun169/agentops_bootcamp` (prompt-release runs for v2 to v5, pull request #5), 2026-12-13. The model answers
differently from run to run: your pass counts can differ by a case or two.

## Production checklist

| Rule | Where |
|---|---|
| Traces are separated by environment; only `production` is scored online | `compose.yaml` `LANGFUSE_TRACING_ENVIRONMENT: production`; rule filter `Environment any of production` |
| Evaluators read one observation that holds the question and the answer | `runs.py` root `agent-run`; rule filter `Is Root Observation = true` |
| Cheap checks on every run, the judge on a sample | rules: `cites_sources` 100 %, `answers_question` 50 % |
| A person reviews flagged runs and a random sample | `evals/review_queue.py`, annotation queue `daily-review` |
| A failure becomes a case that keeps a link to its trace | `evals/add_from_trace.py` (`source_trace_id`) |
| The gate replays recorded tool results (a red build means the agent changed, not the web) | `gate.py` `replay_search`; item `metadata.search_results` |
| Gate per case, not on an average; missing cases fail | `gate.py` `newly_failing`, `missing` |
| The baseline is approved by a person and pins the dataset and evaluator versions | `approved-baseline.json` `dataset_version`, `evaluators`; `gate.py --approve` runs locally only |
| The prompt lives only in Langfuse; the service runs the version under a label | `agent.py` `get_prompt(label=…)`; no prompt file, no fallback |
| A version goes live only after the gate and an approval; rollback moves the label, no redeploy | `prompt-release.yml` `needs: gate`, `environment: production`; Langfuse UI or `prompt_release.py promote --version N` |
| Only the release can move `production` | protected labels (Pro + Teams add-on, Enterprise); on Hobby and Core it is a team rule |
| CI: actions pinned by commit, no credentials kept, one run per PR, forks stopped, inputs validated | `eval-gate.yml`, `prompt-release.yml` |
| The app never runs an unknown prompt | `main.py` loads the prompt at start-up and stops if the label does not exist |

## Tests

`uv run pytest -q` → `34 passed`, offline: no key, nothing sent to Langfuse (the prompt is a stub in
`tests/conftest.py`).

## References

- Langfuse: [AI engineering loop](https://langfuse.com/academy/ai-engineering-loop) ·
  [environments](https://langfuse.com/docs/observability/features/environments) ·
  [managing environments (FAQ)](https://langfuse.com/faq/all/managing-different-environments) ·
  [online evaluation](https://langfuse.com/docs/evaluation/get-started/evaluate-production-traffic) ·
  [LLM-as-a-judge](https://langfuse.com/docs/evaluation/evaluation-methods/llm-as-a-judge) ·
  [code evaluators](https://langfuse.com/docs/evaluation/evaluation-methods/code-evaluators) ·
  [annotation queues](https://langfuse.com/docs/evaluation/evaluation-methods/annotation-queues) ·
  [error analysis](https://langfuse.com/academy/monitoring/error-analysis)
- Datasets and experiments: [datasets](https://langfuse.com/docs/evaluation/experiments/datasets) ·
  [experiments via SDK](https://langfuse.com/docs/evaluation/experiments/experiments-via-sdk) ·
  [experiments in CI/CD](https://langfuse.com/docs/evaluation/experiments/experiments-ci-cd) ·
  [experiment-action](https://github.com/langfuse/experiment-action)
- Prompts: [version control and labels](https://langfuse.com/docs/prompt-management/features/prompt-version-control) ·
  [caching](https://langfuse.com/docs/prompt-management/features/caching) ·
  [GitHub integration](https://langfuse.com/docs/prompt-management/features/github-integration)
- GitHub: [protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches) ·
  [deployment environments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments) ·
  [security hardening for GitHub Actions](https://docs.github.com/en/actions/reference/security/secure-use)
