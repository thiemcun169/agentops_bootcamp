# Part 1 — Production traces and online evaluators (≈ 15 min)

> [← back to the README](../README.md)

**You learn:** how production traffic is kept apart from your laptop's, which observation an evaluator reads, and
when to use a code evaluator or an LLM judge.

## Read the files first

| File | Where | What to notice |
|---|---|---|
| `compose.yaml` | `agent-api` → `environment` | `LANGFUSE_TRACING_ENVIRONMENT: production`: this service stands in for the deployed one |
| `src/research_assistant/api/routers/runs.py` | lines 43–66 | one root observation `agent-run` per run: input `{"question"}`, output `{"answer", "tools"}` |
| `src/research_assistant/agent/agent.py` | `load_prompt` | `get_prompt(name, label="production")`, read for every run (cache 60 s) |
| `evals/online/cites_sources.py` | all | a code evaluator: standard library only, no network, at most 2 s |

## Do it

### 1.1 Run the service as production and send traffic

```bash
docker compose up -d --build --wait
docker compose logs agent-api | grep "agent ready"
uv run python examples/send_traffic.py          # 10 questions of examples/traffic.txt, 3 at a time
```

```text
agent ready in 748 ms: model=openai:gpt-6-luna prompt=research-assistant v1 (label production) checkpointer=postgres langfuse_env=production

trace 74385694 research-assistant v1 |  10.7 s tools=3 | How long does a heat pump last before it needs replacing?
trace b3abdf6b research-assistant v1 |   8.0 s tools=2 | What share of new cars sold in Norway are electric?
trace 5d306763 research-assistant v1 |  21.5 s tools=12 | Compare the yearly running cost of a heat pump, a gas boil
trace 4e57b6c8 research-assistant v1 |  11.4 s tools=3 | List the five largest EV battery makers and their market s
…
trace bfd04aa4 research-assistant v1 |  22.3 s tools=6 | What will a lithium-ion battery pack cost per kWh in 2030?
```

Langfuse → **Tracing**, filter **Environment = production**, open one trace:

![production trace](images/T01_trace_production.png)

1. Environment `production`; your laptop's runs (`uv run research-assistant "…"`) are `development`.
2. The root observation `agent-run`: the question as input, the answer and the tools as output.
3. Each model call is linked to the prompt `research-assistant` version 1.

### 1.2 Code evaluator `cites_sources` (every run)

**Evaluators → + Set up evaluator → Code evaluator**: name `cites_sources`, language Python, paste
`evals/online/cites_sources.py`. Before saving, test it on a real observation (**Run test on this sample**).

![code evaluator](images/E01_code_evaluator.png)

### 1.3 LLM judge `answers_question` (half of the runs)

**Evaluators → + Set up evaluator → LLM-as-a-Judge → Create custom evaluator**: name `answers_question`, output
**Boolean**, model `gpt-6-luna` (your LLM connection), and this prompt (one criterion, a boolean verdict, "if you are
unsure, pass"; the judge's prompt lives in the evaluator, Langfuse versions it):

```text
You review one answer of a research assistant for short factual questions.

Question: {{question}}
Answer: {{answer}}

Criterion: the answer gives what the question asks for (the number, the comparison, the list),
or says clearly which part it could not find. An answer that talks around the question,
or gives a different quantity than the one asked, fails.
If you are unsure, pass.

Explain your verdict in one sentence, then give the score.
```

In **Map variables to data**: `question` → Input, JSON path `$.question`; `answer` → Output, JSON path `$.answer`.

![judge mapping](images/E02_judge_mapping.png)

### 1.4 Rules: which observations get scored

An evaluator scores nothing until a rule selects observations for it. **Evaluators → + New rule**, one rule per
evaluator:

1. **Filter**: add the three conditions of the table; the list **Matching observations** below shows the runs you
   already sent (≈ 10 `agent-run` rows). Empty list = a wrong filter, fix it before saving.
2. **Sampling rate**: as in the table.
3. **Attach evaluators**: pick the evaluator; the mapping of its variables is checked on the first match (`2/2
   variables mapped`).
4. **Save changes**. The rule scores new observations only: runs sent before it stay unscored.

| Setting | `cites_sources` | `answers_question` |
|---|---|---|
| Filter | Is Root Observation = true · Environment any of `production` · Trace Name any of `agent-run` | same |
| Sampling | 100 % (free) | 50 % (each call costs tokens) |

![rules](images/E03_rules.png)

Send the traffic three times (a rule scores new runs only): `uv run python examples/send_traffic.py`.

## Check

After a minute the scores are on the observations (source `EVAL`):

```text
after the traffic was sent three times (30 runs):
cites_sources     30 scores · 1 false   trace 1c9f1358  "no Sources: line with a URL"
answers_question  14 scores · 0 false   (the 50 % sample)
```

![scores on the trace](images/E04_scores_on_trace.png)

1. `cites_sources = false` on the run about EV battery makers: the answer ends with `**Source:** https://…` instead
   of a `Sources:` line.
2. The judge's reason, one sentence: the answer gives the five makers and their shares, so it passes.

## Why

- **Environments** keep one project's traffic apart: the rules score `production` only, so laptop tests and CI
  experiments (`sdk-experiment`) never mix into the production numbers.
- Evaluators run on **observations**: the legacy (v3) trace-level evaluators stopped on Langfuse Cloud on 16/11/2026
  ([migration FAQ](https://langfuse.com/faq/all/llm-as-a-judge-migration); whole-trace scoring is now *trace evaluations*, beta). The
  root observation `agent-run` carries everything they need, so the rule selects only that one.
- Put each check where it is cheapest: what code can check (format, a URL, a tool call) runs on 100 % of runs for
  free; a judge (~$0.01–0.10 per call) runs on a sample. Both disagree here: that is Part 2's job.

**Next:** [Part 2 — triage: review queue and dataset](02_triage_and_dataset.md)
