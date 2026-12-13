# 0 — Setup (before class, ≈ 20 min)

> [← back to the README](../README.md)

You need: the Session 04 repository on **your own GitHub account**, Docker (Session 03), your OpenAI and Tavily keys,
and a free Langfuse Cloud account. Keep the repository **public**: on GitHub Free the branch rule and the
`production` environment's required reviewer work on public repositories only. The keys stay safe there: they live in
GitHub Secrets, never in the code, and pull requests from forks get no secrets.

## 1. Bring the Session 07 code into your repository

```bash
cd <your-repo> && git switch main && git pull && git switch -c continuous-eval
LAB=<path-to>/agentops_bootcamp/sessions/07_continuous_eval      # this folder, the answer key
cp -r $LAB/src $LAB/static $LAB/tests $LAB/evals $LAB/examples $LAB/.github \
      $LAB/pyproject.toml $LAB/uv.lock $LAB/compose.yaml $LAB/Dockerfile $LAB/.dockerignore $LAB/.env.example .
rm evals/approved-baseline.json      # the instructor's baseline: you approve your own in Part 3
export UV_PROJECT_ENVIRONMENT=venvAO07 && uv sync --frozen
uv run pytest -q
```
```text
34 passed in 3.00s
```
The tests run offline: no key, nothing sent to Langfuse. Commit on the branch; nothing goes to `main` without a pull
request. The PR is opened at the end of Part 3, once the baseline exists: its first CI run needs it.
```bash
git add -A && git commit -m "Session 07: Langfuse tracing, evals, eval gate and prompt release"
git push -u origin continuous-eval
```
`$LAB/.github` brings the two workflows of the session: `.github/workflows/eval-gate.yml` (runs on each PR) and
`.github/workflows/prompt-release.yml` (you run it by hand in Part 4). Check that they are in your branch:
`git ls-files .github/workflows`. If Actions is off for the repository: **Settings → Actions → General → Allow all
actions**.

## 2. A Langfuse project and its keys

1. Sign up at <https://cloud.langfuse.com> (EU) or <https://us.cloud.langfuse.com> (US). The free **Hobby** plan is
   enough for this lab.
2. Create an organization, then a project: `agentops-research-assistant`.
3. Project **Settings → API Keys → + Create new API key**, name `agentops-lab`, role **Developer**. Copy the public key
   (`pk-lf-…`) and the secret key (`sk-lf-…`): the secret is shown once.

![api keys](images/S01_api_keys.png)

Add them to your `.env` (the Session 04 file with the OpenAI and Tavily keys):
```bash
cat .env.example | sed -n '/Session 07/,$p' >> .env      # then fill in the two keys and the region
```
```text
LANGFUSE_PUBLIC_KEY=pk-lf-…
LANGFUSE_SECRET_KEY=sk-lf-…
LANGFUSE_BASE_URL=https://us.cloud.langfuse.com     # the region of your project
LANGFUSE_TRACING_ENVIRONMENT=development
PROMPT_LABEL=production
```

> [!NOTE]
> **One project, several environments.** Your laptop sends traces as `development`, the service as `production`,
> experiments as `sdk-experiment`. Langfuse recommends this when the same team works on all of them: prompts,
> datasets and evaluators are shared inside a project. Separate projects (one per environment) give separate keys,
> members and data retention, but then prompts and datasets must be copied between them ([FAQ: managing
> environments](https://langfuse.com/faq/all/managing-different-environments)).

## 3. Prompt v1 with the label `production`

The prompt lives **only in Langfuse**: no copy in git, no file in the image. The service asks Langfuse for the version
that carries the label `production` (cached 60 s), so a new version goes live by moving the label, without a
redeploy. Create version 1:

**Prompts → + New prompt**: name `research-assistant`, type **Text**, paste the text below, tick the label
**production**, commit message `v1: bullets and a Sources line`, **Create prompt**.

```text
You are a research assistant for short factual questions.

Search the web before you state a number, and use the calculator for any arithmetic.
Answer in at most 3 bullet points. End with one line "Sources:" followed by the URLs you used.
If the sources disagree, give the range and say so.
```

![prompt v1](images/S02_prompt_v1.png)

1. The version list: each version shows its labels. Here, at the end of the lab, `production` is on v5; right after
   this step you see only version 1 with `production` and `latest` (Langfuse moves `latest` to every new version).
2. The text of the selected version. (In the instructor's project, v1–v4 carry the commit message of an earlier
   version of this lab; yours carry the messages you type.)

Check that the code sees it:

```bash
uv run python evals/prompt_release.py show
```
```text
research-assistant: production v1, latest v1
```

> [!IMPORTANT]
> The service has **no fallback prompt**: if Langfuse has no `production` version, it refuses to start. That is on
> purpose. A hidden copy in the code would drift from Langfuse, and you would not know which text answered.
> Once fetched, the SDK keeps serving the cached version if Langfuse is briefly down.

## 4. An LLM connection for the judge

The LLM judge of Part 1 runs inside Langfuse with your OpenAI key. **Settings → LLM Connections → + Add LLM
Connection**: LLM adapter `openai`, Provider name `openai`, API key: your OpenAI key, **Create connection**.

![llm connection](images/S03_llm_connection.png)

> [!TIP]
> Creating an LLM connection needs the Owner or Admin role in the project. The `agentops-lab` key (Developer) cannot
> do it: the application's key gets only what the application needs.

## 5. GitHub: secrets for the two workflows

Repository → **Settings → Secrets and variables → Actions**:

| Kind | Name | Value |
|---|---|---|
| Secret | `OPENAI_API_KEY`, `TAVILY_API_KEY` | your keys |
| Secret | `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | the `agentops-lab` keys |
| Variable | `LANGFUSE_BASE_URL` | e.g. `https://us.cloud.langfuse.com` |

The branch rule and the `production` environment come in [Part 4](04_release_gate.md), step 4.1: the rule needs the
check `regression`, which GitHub knows only after the gate has run once.

**Next:** [Part 1 — production traces and online evaluators](01_traces_and_online_evaluators.md)
