# Part 3 — Experiment: baseline and candidate (≈ 13 min)

> [← back to the README](../README.md)

**You learn:** how an experiment compares two prompt versions case by case, what the approved baseline pins, and
why a person, not the CI job, approves it.

## Read the files first

| File | Where | What to notice |
|---|---|---|
| `evals/gate.py` | `make_task` | the agent of the app, with `web_search` replaced by the results recorded in the item |
| same file | `experiment` | `run_experiment` + checks, then each case compared with the baseline: `REGRESSION`, `FIXED`, `missing` |
| `src/research_assistant/evaluators.py` | `case_passed`, `EVALUATORS_VERSION` | one verdict per case; the hash of the checks |
| `src/research_assistant/agent/agent.py` | `load_prompt` | `PROMPT_VERSION` set → that version; otherwise the label `production` |

## Do it

### 3.1 Baseline: prompt v1, reviewed, approved

```bash
uv run python evals/gate.py --approve        # ≈ 4 min for 17 cases
```
```text
PASS  calc-battery-hours             baseline=-  NEW
…
FAIL  num-heat-pump-cop              baseline=-  NEW
…
PASS  prod-1c9f1358                  baseline=-  NEW
research-assistant v1: pass_rate 16/17 · newly failing 0 · missing 0
https://us.cloud.langfuse.com/project/…/experiments/results?baseline=c8e8230539bc1700
saved approved-baseline.json
GATE PASSED
```
Your numbers can differ (the agent's steps vary from run to run). Read the run in Langfuse before you commit the
file: `num-heat-pump-cop` fails because the agent searched until the
recursion limit; it is now a **known failure**. `approved-baseline.json` pins what the comparison depends on:
```json
{ "dataset": "research-assistant-cases", "dataset_version": "2026-12-13T15:47:46Z",
  "evaluators": "2e848a3d0c24", "prompt": "research-assistant v1",
  "source_run": "https://us.cloud.langfuse.com/project/…/experiments/results?baseline=c8e8230539bc1700",
  "cases": { "prod-1c9f1358": true, "num-heat-pump-cop": false, … } }
```

The baseline is reviewed like code. Commit it on the branch and open the pull request of the session:
```bash
git add evals/approved-baseline.json
git commit -m "Approve the v1 baseline: 16/17, num-heat-pump-cop known failure" && git push
gh pr create --fill          # or the "Compare & pull request" link GitHub shows after the push
```
The PR touches `src/` and `evals/`, so `eval-gate` runs on it (job `regression`, ≈ 3 min): your branch's code, the
prompt under `production`, your baseline. Green → **Merge**, then `git switch main && git pull`. Red → read the
failing case in the experiment link of the job log before you merge anything.

The merge is what brings `prompt-release.yml` to `main`. GitHub offers **Run workflow** only for workflows on the
default branch: before the merge, `prompt-release` is not in the Actions tab; after it, **Actions** lists
`prompt-release` and its **Run workflow** button (used in Part 4).

### 3.2 Candidate: shorter answers

Product asks for shorter answers on mobile. Write the candidate **in Langfuse**: **Prompts → research-assistant →
+ New version**, paste the text, **no label**, commit message `v2: one or two sentences for mobile`, **Save**.

```text
You are a research assistant for short factual questions.

Answer in one or two sentences, without lists: the mobile app has little space.
Use the calculator for any arithmetic.
```

The service still runs v1 (the new version has no label). Test v2 against the baseline:
```bash
PROMPT_VERSION=2 uv run python evals/gate.py
```
```text
FAIL  mixed-ev-range-winter          baseline=PASS  REGRESSION
…
FAIL  num-heat-pump-cop              baseline=FAIL
…
FAIL  prod-1c9f1358                  baseline=PASS  REGRESSION
research-assistant v2: pass_rate 6/17 · newly failing 10 · missing 0
GATE FAILED: cases that passed in the approved baseline now fail: mixed-ev-range-winter, mixed-heat-pump-savings, num-ev-battery-degradation, …
```
Nothing to undo: v2 sits in Langfuse without a label, and no service reads it.

**Experiments** → select the two runs → **Compare**:

![compare](images/X01_compare_runs.png)

1. Same item, two runs: v1 passes, v2 fails `cites_sources` (no `Sources:` line).
2. Open the trace of each run from the cell.

## Check

- The PR is merged with `regression` green; `evals/approved-baseline.json` is on `main` with 17 cases (16 true, 1 false in the instructor's run). (The file in this folder is the later v5 baseline from Part 4: 17 true.)
- Two experiment runs on `research-assistant-cases`: v1 16/17, v2 6/17.

## Why

- The gate compares **each case** with the baseline, not an average: 16/17 → 16/17 can still hide a newly failing case.
  A case already failing in the baseline is a known failure: it does not block, a fix shows as `FIXED`.
- The baseline pins the **dataset version** (later items are left out until someone approves a new baseline), the
  **evaluator version** (changed checks = a new baseline in the same PR) and the **source run** (read it in Langfuse).
- Same prompt, same question: the agent still takes different steps from run to run. `prod-1c9f1358` failed once in
  production and passed in the baseline run. A person reads the run before approving it; CI never writes the baseline.

**Next:** [Part 4 — release: eval gate and prompt label](04_release_gate.md)
