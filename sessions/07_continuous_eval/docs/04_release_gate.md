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
| `.github/workflows/eval-gate.yml` | `on`, `concurrency` | runs on PRs that touch code, evals or dependencies, with the prompt under `production`; a new push cancels the old run |
| both files | steps | stop if no secrets (fork PRs); actions pinned by commit; `dataset_version` from the baseline |
| `evals/prompt_release.py` | `promote` | `update_prompt(name, version, new_labels=["production"])` |

Two kinds of change, two paths, one gate:

| What changes | Where it is written | What runs the gate | What goes live |
|---|---|---|---|
| Prompt text | Langfuse, a new version without a label | `prompt-release` (you type the version) | the label moves to that version (after approval) |
| Code, evals, dependencies | a pull request | `eval-gate` (required check `regression`) | the merge, then your normal deploy |

## Do it

### 4.1 Protect `main` and the release

Before you start: the two workflow files and `evals/approved-baseline.json` are on `main` ([setup](00_setup.md)
step 1, Part 3.1), and the secrets of [setup step 5](00_setup.md) are set.

1. **Actions → eval-gate → Run workflow**, branch `main`. ≈ 3 min, green: the gate runs your baseline's dataset with
   the prompt under `production` (v1). Red here = fix it first ([troubleshooting](troubleshooting.md)). This first
   run also makes the check `regression` known to GitHub, so step 2 can require it.
2. **Settings → Branches → Add classic branch protection rule**: Branch name pattern `main`; tick **Require a pull
   request before merging** and **Require status checks to pass before merging**, search and add `regression`;
   **Create**. Free on public repositories; private ones need GitHub Pro.
3. **Settings → Environments → New environment**: name `production`, **Configure environment**; tick **Required
   reviewers** and add yourself; **Deployment branches and tags** → **Protected branches only**; **Save protection
   rules**. Without this environment `promote` runs at once, with no approval. Required reviewers need a public
   repository on GitHub Free, Pro and Team ([docs](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)).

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

The baseline has a known failure (`num-heat-pump-cop`: too many searches) and production showed a broken `Sources`
line (`prod-1c9f1358`). In Langfuse, **+ New version** without a label:

```text
You are a research assistant for short factual questions.

Search the web before you state a number, and use the calculator for any arithmetic, even a simple one.
Search at most 3 times. If the results still do not answer the question, answer with what you found and say what is missing.
Answer in at most 3 bullet points, without links in the text. If the question asks for a longer list, put the list in one bullet, separated by semicolons.
Always end with a last line that starts with "Sources:" followed by the URLs you used, even if there is only one.
If the sources disagree, give the range and say so.
```

Run **prompt-release** with its version (v3 in your project). In the instructor's project this text is **v5**:
two earlier drafts were red, and each red was right.

| Version | Gate | Why |
|---|---|---|
| v3 | red 16/17 | `num-heat-pump-cop` FIXED, but `mixed-heat-pump-savings` did the sum without the calculator |
| v4 | red 16/17 | `prod-1c9f1358` asks for *five* battery makers: five bullets, against "at most 3 bullets" |
| v5 | **green 17/17** | the text above: "even a simple one", long lists in one bullet |

![runs](images/G06_runs_list.png)

Red on your side too? Read the failing case in the experiment, write the next version and run `prompt-release`
again: the version numbers grow, red versions just stay without a label.

Run #2 is a workflow bug fixed while writing this lab; #3–#5 are v2–v4 (red); #6 is v5 (green); #7 waits for approval.

```text
PASS  num-heat-pump-cop              baseline=FAIL  FIXED
research-assistant v5: pass_rate 17/17 · newly failing 0 · missing 0
```

### 4.4 Approve, then check the service

`promote` waits: open the run, read the experiment link in the `gate` log, then **Review deployments** → tick
`production` → optional comment → **Approve and deploy**.

```text
research-assistant: label production v1 -> v5
```
No redeploy. The SDK cache (60 s) is **stale-while-revalidate**: the first request after the cache expired still gets
the old version while a background fetch brings the new one, and the next requests get v5. Measured here: `/v1/info`
said v1, then v5 15 s later. A service that was idle for a while answered its first 3 runs with v1 (each trace
records which version answered, so you can always tell). The UI shows `research-assistant v5` under each answer.

Then a person approves the new baseline, in a pull request like any other change (it touches `evals/`, so the
required check runs on it):
```bash
git switch -c baseline-v5
uv run python evals/gate.py --approve       # production is now v5
git commit -am "Approve baseline: prompt v5" && git push -u origin baseline-v5
gh pr create --fill          # or open the "Compare & pull request" link GitHub shows after the push
```
Wait for `regression` to turn green, then **Merge**. (From now on every change to `main` goes through a PR. As the repository
owner GitHub lets you bypass the rule; tick **Do not allow bypassing the above settings** if you want it to bind you
too.)

![baseline PR](images/G05_baseline_pr.png)

### 4.5 Roll back

A problem in production? **Langfuse → Prompts → research-assistant → version 1 → label `production`** (or
`uv run python evals/prompt_release.py promote --version 1`):
```text
research-assistant: label production v5 -> v1
```
The service answered with v1 after 45–60 s (the cache). Nothing to revert in git: git never held the prompt.
Move the label back to v5 when you are done.

## Check

- `prompt-release` v2: `gate` red, `promote` skipped. v5: `gate` green, approved, label on v5.
- `/v1/info` shows v5, then v1 after the rollback, then v5.
- The baseline PR is green on `regression` and `approved-baseline.json` says `research-assistant v5`.

## Why

- Langfuse **deploys a prompt by its label**: a release and a rollback are a label move, with no build and no
  redeploy. Pinning a version number in code would put every prompt change through a deploy.
- **One source for the prompt: Langfuse.** Versions are immutable, so the version the gate tested is byte for byte
  the version that goes live. A copy in git or a fallback string in code would drift and hide which text answered.
- **The gate is only as strong as who can move the label.** On the Hobby plan anyone with project access can set
  `production` in the UI and skip the gate: the gate is a team rule. **Protected labels** (Pro with the Teams
  add-on, or Enterprise; not on Hobby or Core) let only project admins and owners move `production`. Large teams can also give production its own project and copy the
  released version there.
- One run per case is noisy: v3 failed a case that v1 and v5 passed. Before you trust a red or green, rerun the case
  (`gate.py` with the version) or look at its traces; a case that flips often needs a clearer prompt or check.
- A production-grade gate: required check for code, per-case comparison, pinned dataset and evaluators, actions
  pinned by commit, no secrets for forks, validated inputs, one release at a time, an approval before the label moves.

**Next:** [Go further](05_go_further.md)
