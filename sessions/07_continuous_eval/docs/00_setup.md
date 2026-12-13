# 0 — Setup (before class, ≈ 20 min)

> [← back to the README](../README.md)

You need: the Session 04 repository on GitHub, Docker (Session 03), your OpenAI and Tavily keys, and a free Langfuse
Cloud account.

## 1. Bring the Session 07 code into your repository

```bash
cd <your-repo> && git switch main && git pull
LAB=<path-to>/agentops_bootcamp/sessions/07_continuous_eval      # this folder, the answer key
cp -r $LAB/src $LAB/static $LAB/tests $LAB/evals $LAB/prompts $LAB/examples $LAB/.github \
      $LAB/pyproject.toml $LAB/uv.lock $LAB/compose.yaml $LAB/.env.example .
export UV_PROJECT_ENVIRONMENT=venvAO07 && uv sync --frozen
uv run pytest -q
```
```text
34 passed in 3.00s
```
The tests run offline: no key, nothing sent to Langfuse.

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

The service runs the prompt version that carries the label `production`. Create version 1 from the file in git:

**Prompts → + New prompt**: name `research-assistant`, type **Text**, paste `prompts/research-assistant.txt`, tick
the label **production**, **Create prompt**.

![prompt v1](images/S02_prompt_v1.png)

1. Version 1 carries `production` (and `latest`, which Langfuse moves to every new version).

<details>
<summary>Or with the script used in Part 4</summary>

```bash
uv run python evals/prompt_release.py promote
```
```text
research-assistant: label production none -> v1
```
</details>

## 4. An LLM connection for the judge

The LLM judge of Part 1 runs inside Langfuse with your OpenAI key. **Settings → LLM Connections → + Add LLM
Connection**: LLM adapter `openai`, Provider name `openai`, API key: your OpenAI key, **Create connection**.

![llm connection](images/S03_llm_connection.png)

> [!TIP]
> Creating an LLM connection needs the Owner or Admin role in the project. The `agentops-lab` key (Developer) cannot
> do it: the application's key gets only what the application needs.

## 5. GitHub: secrets and protection (needed in Part 4)

Repository → **Settings → Secrets and variables → Actions**:

| Kind | Name | Value |
|---|---|---|
| Secret | `OPENAI_API_KEY`, `TAVILY_API_KEY` | your keys |
| Secret | `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | the `agentops-lab` keys |
| Variable | `LANGFUSE_BASE_URL` | e.g. `https://us.cloud.langfuse.com` |

Then two settings that make the gate and the release real (screenshots in [Part 4](04_release_gate.md)):
- **Settings → Branches → Add branch ruleset** (or classic rule) for `main`: **Require status checks to pass** →
  `regression`. Free on public repositories; private ones need GitHub Pro.
- **Settings → Environments → New environment** `production` → **Required reviewers**: you.

**Next:** [Part 1 — production traces and online evaluators](01_traces_and_online_evaluators.md)
