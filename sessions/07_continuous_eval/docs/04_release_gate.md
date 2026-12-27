# Part 4 — Release: eval gate and prompt label (≈ 20 min)

> [← back to the README](../README.md)

**You learn:** how a prompt version written in Langfuse goes to production behind a gate and an approval, how code
changes are gated by a required check, and how a rollback takes one minute without a redeploy.

![release flow](images/release_flow.png)

## Read the files first

| File | Where | What to notice |
|---|---|---|
| `.github/workflows/prompt-release.yml` | `on`, `jobs` | run by hand with a Langfuse version: `gate` tests exactly that version, `promote` waits for the `production` environment's reviewer |
| same file | `Check the input` | the version is read from `env` and must be a number: nothing typed in the form reaches a shell script |
| `.github/workflows/eval-gate.yml` | `changes`, `regression` | every PR; the paid run only if code, evals or dependencies changed, with the prompt under `production`; a new push cancels the old run |
| both files | steps | actions pinned by commit; `dataset_version` from the baseline; `eval-gate` stops if a fork PR gets no secrets |
| `evals/prompt_release.py` | `promote` | `update_prompt(name, version, new_labels=["production"])` |

Two kinds of change, two paths, one gate:

| What changes | Where it is written | What runs the gate | What goes live |
|---|---|---|---|
| Prompt text | Langfuse, a new version without a label | `prompt-release` (you type the version) | the label moves to that version (after approval) |
| Code, evals, dependencies | a pull request | `eval-gate` (required check `regression`) | the merge, then your normal deploy |

## Do it

### 4.1 Protect `main` and the release

The PR of Part 3.1 is merged: the workflows and your baseline are on `main`, and its `eval-gate` run made the check
`regression` known to GitHub.

1. **Settings → Branches → Add classic branch protection rule**: Branch name pattern `main`; tick **Require a pull
   request before merging** (untick **Require approvals**: alone, you cannot approve your own PR) and **Require status
   checks to pass before merging**, search and add `regression`; **Create**.
2. **Settings → Environments → New environment**: name `production`, **Configure environment**; tick **Required
   reviewers** and add yourself; **Deployment branches and tags** → **Protected branches only**; **Save protection
   rules**. Without this environment `promote` runs at once, with no approval.

### 4.2 Release v2: red, nothing moves

**Actions → prompt-release → Run workflow** (top right of the runs list): branch `main`, **version** `2`, **Run
workflow**.

```text
FAIL  mixed-ev-range-winter          baseline=PASS  REGRESSION
…
FAIL  prod-1c9f1358                  baseline=PASS  REGRESSION
research-assistant v2: pass_rate 6/17 · newly failing 10 · missing 0
Error: Experiment run failed: 1 regression(s), 0 script error(s).
```
`gate` fails, `promote` is **skipped**: the label stays on v1 and the service never saw v2.

### 4.3 A candidate that fixes the known failure

In the instructor's run the baseline had a known failure (`num-heat-pump-cop`: too many searches) and production
showed a broken `Sources` line (`prod-1c9f1358`); the text below fixes both. Start from it, then fit it to your
failing cases. In Langfuse, **+ New version** without a label:

```text
You are a research assistant for short factual questions.

Search the web before you state a number, and use the calculator for any arithmetic, even a simple one.
Search at most 3 times. If the results still do not answer the question, answer with what you found and say what is missing.
Answer in at most 3 bullet points, without links in the text. If the question asks for a longer list, put the list in one bullet, separated by semicolons.
Always end with a last line that starts with "Sources:" followed by the URLs you used, even if there is only one.
If the sources disagree, give the range and say so.
```

Run **prompt-release** with its version (v3 in your project). Red? Read the failing case in the experiment, write
the next version, run again: red versions stay without a label. Below, **vN** is your green version. In the
instructor's project this text is v5; two drafts before it were red, and each red was right:

| Version | Gate | Why |
|---|---|---|
| v3 | red 16/17 | `num-heat-pump-cop` FIXED, but `mixed-heat-pump-savings` did the sum without the calculator |
| v4 | red 16/17 | `prod-1c9f1358` asks for *five* battery makers: five bullets, against "at most 3 bullets" |
| v5 | **green 17/17** | the text above: "even a simple one", long lists in one bullet |

![runs](images/G06_runs_list.png)

```text
PASS  num-heat-pump-cop              baseline=FAIL  FIXED
research-assistant v5: pass_rate 17/17 · newly failing 0 · missing 0
```

### 4.4 Approve, then check the service

`promote` waits: open the run, read the experiment link in the `gate` log, then **Review deployments** → tick
`production` → **Approve and deploy**.

```text
research-assistant: label production v1 -> v5
```
No redeploy. The SDK cache (60 s) is **stale-while-revalidate**: the first request after it expires still gets the old
version while a background fetch brings the new one. Measured here: `/v1/info` said v1, then v5 15 s later; an idle
service answered its first 3 runs with v1. Each trace records which version answered.

Then approve the new baseline in a pull request (it touches `evals/`, so `regression` runs on it):
```bash
git switch main && git pull && git switch -c baseline-vN
uv run python evals/gate.py --approve       # runs the version under production (vN) and saves it
git commit -am "Approve baseline: prompt vN" && git push -u origin baseline-vN
gh pr create --fill          # or the "Compare & pull request" link GitHub shows after the push
```
`regression` green → **Merge**.

![baseline PR](images/G05_baseline_pr.png)

### 4.5 Roll back

A problem in production? **Langfuse → Prompts → research-assistant → version 1 → label `production`** (or
`uv run python evals/prompt_release.py promote --version 1`):
```text
research-assistant: label production v5 -> v1
```
The service answered with v1 after 45–60 s (the cache). Nothing to revert in git. Move the label back to vN when you
are done.

## Check

- `prompt-release` v2: `gate` red, `promote` skipped. vN: `gate` green, approved, label on vN.
- `/v1/info` shows vN, then v1 after the rollback, then vN.
- The baseline PR is merged with `regression` green; `approved-baseline.json` says `research-assistant vN`.

## Why

- Langfuse **deploys a prompt by its label**: release and rollback are a label move, no build, no redeploy. Versions
  are immutable, so the version the gate tested is the version that goes live; a copy in git or a fallback string in
  code would drift and hide which text answered.
- **The gate is only as strong as who can move the label.** On Hobby anyone with project access, and any key, can
  set `production`, including a PR's code that runs in CI with the Langfuse key: the gate is a team rule.
  **Protected labels** (Pro with the Teams add-on, or Enterprise) let only admins and owners move it.
- One run per case is noisy: v3 failed a case that v1 and v5 passed. Before you trust a red or green, rerun the case
  (`PROMPT_VERSION=N gate.py`) or read its traces.

**Next:** [Go further](05_go_further.md)
