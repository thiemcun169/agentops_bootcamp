# Session 05 — CI/CD with GitHub Actions

## Goal

The Session 04 service stops being deployed from a laptop. Every pull request is **linted and tested** by GitHub
Actions; every merge to `main` is **built once, deployed to Cloud Run without traffic, smoke-tested**, and goes live
only after a reviewer approves. A rollback is one button. GitHub signs in to Google Cloud with **Workload Identity
Federation**: no key is stored on GitHub.

```
pull request ──► ci.yml: ruff + pytest (offline, no key) ──► required check ──► merge
main ──► deploy.yml: test ──► build (image tag = commit) ──► staging (revision 0 %, tag candidate, smoke test)
                                                         ──► production (reviewer approves, 100 % traffic)
rollback.yml: all traffic back to an older revision        live-smoke.yml: real model, every night
```

## Folder

```
05_ci_cd/
  .github/workflows/
    ci.yml            lint + offline tests on every pull request (also called by deploy.yml)
    deploy.yml        test → build → staging (no traffic) → production (approval)
    rollback.yml      workflow_dispatch: 100 % traffic to a revision you name
    whoami.yml        workflow_dispatch: checks the GitHub → Google Cloud trust
    live-smoke.yml    nightly: real model and Tavily on two fixed questions
  deploy/setup_wif.sh   one-time Workload Identity setup (pool, provider, deployer service account)
  tests/                offline: API, config, Docker files, tools, agent behaviour, workflows
  tests_live/           calls the real model (marker `live`, never in a default run)
  src/research_assistant/   the Session 04 service + GET /version + git_sha in /v1/info
  …                     everything else as in Session 04
```

## Changes from Session 04

| What | Why |
|---|---|
| `GET /version` (public) and `git_sha` in `/v1/info`, from `GIT_SHA` set at deploy | the smoke test checks that the new revision runs the commit just built; the UI header shows it |
| `build_agent(settings, model=…)` | tests run the real agent loop and tools with a fake model |
| `tests/test_agent_behaviour.py`, `tests/test_workflows.py`, `tests_live/` | behaviour tests without a key; the workflows checked like code; live tests kept apart |
| `ruff` in the dev group, rule set pinned in `pyproject.toml`; pytest marker `live` excluded by default | the CI must not turn red on a tool update or spend tokens |
| `.github/workflows/`, `deploy/setup_wif.sh`, `GITHUB_REPO` and `DEPLOYER_SA` in `deploy/cloudrun.env.example` | CI/CD |
| `.dockerignore`: `.github/`, `tests_live/` | not part of the image |

## Lab (≈ 80 min, five challenges)

| ⏱ | Challenge | Guide |
|---|---|---|
| 0–15 | **1** · `ci.yml`, required status check, a red pull request | [01 · Continuous integration](docs/01_ci.md) |
| 15–32 | **2** · Agent behaviour tests with a fake model; live tests apart | [02 · Testing the agent](docs/02_agent_tests.md) |
| 32–47 | **3** · Workload Identity Federation, repository variables, `whoami.yml` | [03 · GitHub → Google Cloud](docs/03_github_to_gcloud.md) |
| 47–64 | **4** · `deploy.yml`: build, revision without traffic, smoke test | [04 · Build and deploy a candidate](docs/04_deploy_candidate.md) |
| 64–81 | **5** · Environment `production`, approval, rollback, tag `v0.5.0` | [05 · Production and rollback](docs/05_production_rollback.md) |
| optional | Nightly live smoke test, canary 10 %, rollback drill | [05 · Going further](docs/05_production_rollback.md#going-further) |

## Before class

1. Session 04 done: the service `agent-api` runs on Cloud Run in your project (VM, secrets, runtime service account).
2. **Your own repository** on GitHub with this folder as its root (Part 1.1). Public, or a private repository on a
   paid plan: required reviewers for environments are not available for private repositories on GitHub Free.
3. In this folder:
   ```bash
   export UV_PROJECT_ENVIRONMENT=venvAO05 && uv sync --frozen
   uv run ruff check .        # All checks passed!
   uv run pytest -q           # 47 passed (no key, no network)
   ```
   PowerShell: `$env:UV_PROJECT_ENVIRONMENT="venvAO05"; uv sync --frozen`, then the same `uv run` commands.
4. `cp deploy/cloudrun.env.example deploy/cloudrun.env`, fill `PROJECT_ID`, `DB_HOST` (as in Session 04) and
   `GITHUB_REPO` (`<your user>/<your repo>`).

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `uv sync --locked`: *The lockfile needs to be updated* | `pyproject.toml` changed without `uv lock`; run `uv lock` and commit `uv.lock` |
| The required check stays *Expected — Waiting for status to be reported* | the check name in the ruleset is not the job name: add `test` (the job), not `ci` |
| `google-github-actions/auth` fails at once, asks about `id-token` | `id-token: write` missing in the job's `permissions` |
| auth: *Failed to generate Google Cloud federated token* | the token did not pass the provider's attribute condition: `GITHUB_REPO` in `setup_wif.sh` must be exactly `owner/name` (same case) of the repository that runs the workflow; `WIF_PROVIDER` must be the provider name with the project **number** |
| auth: *Failed to generate OAuth 2.0 Access Token* | the repository may not act as the deployer: step 5 of `setup_wif.sh`, or IAM still propagating (up to 5 min): wait, **Re-run jobs** |
| build: *denied: Permission "artifactregistry.repositories.uploadArtifacts" denied* | the deployer lacks **Artifact Registry Writer** on `agentops` (step 4 of the script) |
| deploy: *Permission 'iam.serviceaccounts.actAs' denied* | the deployer lacks **Service Account User** on `agent-api-runtime` |
| deploy: *Revision … already exists* | same commit deployed twice in one run attempt: use **Re-run jobs** (the suffix holds `run_attempt`) |
| smoke test: *candidate does not run …* | `/version` answered from another revision: check the tag `candidate` in Cloud Run → Revisions |
| The production job never starts | it waits for approval: open the run, **Review deployments** → `production` → **Approve and deploy** |
| New revisions get 0 % after a rollback | traffic is pinned to the old revision; the next `deploy.yml` run moves it back with `--to-latest` |

## References

- GitHub Actions: <https://docs.github.com/en/actions/get-started/understand-github-actions> ·
  workflow syntax <https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax> ·
  reusable workflows <https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows> ·
  environments <https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments> ·
  secure use <https://docs.github.com/en/actions/reference/security/secure-use>
- Rulesets: <https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets>
- uv in GitHub Actions: <https://docs.astral.sh/uv/guides/integration/github/>
- Workload Identity Federation: <https://github.com/google-github-actions/auth> ·
  deploy-cloudrun <https://github.com/google-github-actions/deploy-cloudrun>
- Cloud Run rollouts and rollbacks: <https://docs.cloud.google.com/run/docs/rollouts-rollbacks-traffic-migration>
- Testing LangChain agents: <https://docs.langchain.com/oss/python/langchain/test/unit-testing>
