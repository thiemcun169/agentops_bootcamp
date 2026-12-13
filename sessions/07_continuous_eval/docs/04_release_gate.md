# Part 4 — Release: eval gate and prompt label (≈ 20 min)

> [← back to the README](../README.md)

**You learn:** how a prompt change goes to production like code: a pull request, a required eval check, an approved
release that moves the `production` label, and a rollback that takes seconds.

![release flow](images/release_flow.png)

## Read the files first

| File | Where | What to notice |
|---|---|---|
| `.github/workflows/eval-gate.yml` | `on`, `concurrency` | runs on PRs that touch code, the prompt, evals or dependencies; a new push cancels the old run |
| same file | steps | stop if no secrets (fork PRs); actions pinned by commit; `sync` → `PROMPT_VERSION`; `dataset_version` from the baseline |
| `.github/workflows/prompt-release.yml` | `environment: production` | after the merge, a reviewer approves, then `promote` moves the label; by hand with a version = rollback |
| `evals/prompt_release.py` | `promote` | `update_prompt(name, version, new_labels=["production"])` |

## Do it

### 4.1 Protect `main`

**Settings → Branches**: rule for `main`, **Require status checks to pass before merging** → `regression`.
**Settings → Environments → production**: **Required reviewers** → you.

![branch rule](images/G01_branch_rule.png)

![environment](images/G02_environment.png)

### 4.2 A red pull request

```bash
git switch -c short-answers
cp prompts/candidates/short_answers.txt prompts/research-assistant.txt
git commit -am "Prompt: shorter answers for the mobile app" && git push -u origin short-answers
gh pr create --fill
```
The check `regression` fails; the action comments on the PR:

![red PR](images/G03_pr_red.png)

1. `RegressionError`: 10 cases that passed now fail.
2. `pass_rate` 0.353, and the item results (17).
3. **Merge** is blocked.

### 4.3 A green pull request that fixes two failures

The baseline has a known failure (`num-heat-pump-cop`, too many searches) and production showed a broken `Sources`
line (`prod-1c9f1358`). One prompt change addresses both:
```bash
git switch main && git switch -c search-budget
cp prompts/candidates/search_budget.txt prompts/research-assistant.txt
git commit -am "Prompt: search at most 3 times; one plain Sources line" && git push -u origin search-budget
gh pr create --fill
```

![green PR](images/G04_pr_green.png)

```text
PASS  num-heat-pump-cop              baseline=FAIL  FIXED
research-assistant v3: pass_rate 17/17 · newly failing 0 · missing 0
```

### 4.4 Merge, approve the release, check the service

Merge the green PR. The workflow `prompt-release` waits for your approval (**Review deployments → production →
Approve and deploy**), then moves the label:

![approve](images/G05_approve_release.png)

```text
research-assistant: label production v1 -> v3
```
No redeploy: within 60 s the running service answers with v3 (the UI shows `research-assistant v3` under each
answer; `curl -s $API/v1/info` too).

Then a person approves the new baseline, in a PR like any other change:
```bash
git switch main && git pull && git switch -c baseline-v3
uv run python evals/gate.py --approve && git commit -am "Approve baseline: prompt v3" && git push -u origin baseline-v3
```

### 4.5 Roll back

A problem in production? **Actions → prompt-release → Run workflow**, version `1` (or, in an emergency, Langfuse →
Prompts → version 1 → set label `production`):
```text
research-assistant: label production v3 -> v1
```
Revert the prompt file in a PR afterwards, so git and the label agree again.

## Check

- PR red (blocked) and PR green (merged); the label `production` is on v3, then v1 after the rollback.
- `/v1/info` shows the version under the label.

## Why

- Langfuse **deploys a prompt by its label**; rollback = move the label back, no build and no redeploy. Fetching a
  fixed version number would put every prompt change through a redeploy and lose that.
- **Git holds the text, the label holds the release.** Langfuse's GitHub integration only syncs Langfuse → git; for
  git → Langfuse its docs say to call the prompts API from CI, which is what `prompt_release.py` does.
- Anyone with project access can still move the label in the UI and skip the gate. Close that gap with **protected
  labels** (paid plans) or a separate production project; at least, alert on `cites_sources` after each release.
- A production-grade gate: required check, per-case comparison, pinned dataset and evaluators, actions pinned by
  commit, no secrets for forks, one run per PR, an approval before the label moves.

**Next:** [Go further](05_go_further.md)
