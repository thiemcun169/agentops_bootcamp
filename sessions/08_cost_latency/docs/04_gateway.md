# Part 4 · The AI gateway

> ⏱ ≈ 20 min · [← back to the README](../README.md)

The agent stops calling OpenAI directly. It calls **LiteLLM**, which holds the provider key, and gets a **virtual
key** with a rate limit and a budget. Fallbacks and the spend log live in one place for every app.

```bash
docker compose --profile gateway up -d postgres gateway
curl -s localhost:4000/health/liveliness    # "I'm alive!"
```
`gateway/litellm.yaml` sets only the master key, the database and retries. Models, fallbacks and keys are added in
the UI and kept in Postgres (`STORE_MODEL_IN_DB`), so they survive a restart (database `litellm`, [setup](00_setup.md)
step 3).

> [!IMPORTANT]
> The image is pinned by **version and digest**. litellm 1.82.7/1.82.8 (March 2026) and 1.107.0 (October 2026, Docker
> images included) were published with credential-stealing code
> ([incident report](https://docs.litellm.ai/blog/security-incident-oct-21-2026)), and the proxy gets security fixes
> often. Before a bump, read <https://github.com/BerriAI/litellm/security/advisories> and pick a release a few days
> old, not the newest.

Open <http://localhost:4000/ui>: user `admin`, password = `LITELLM_MASTER_KEY` from `.env`.

## 4.1 Models — Models + Endpoints → Add Model

![add model](images/G1_add_model.png)

Three times, **Add Model** after each row:

| Provider | LiteLLM Model Name(s) | Public Model Name | API Base | OpenAI API Key |
|---|---|---|---|---|
| OpenAI | gpt-6-luna | `gpt-6-luna` | (default) | `os.environ/OPENAI_API_KEY` |
| OpenAI | gpt-6-luna | `gpt-6-luna-backup` | (default) | `os.environ/OPENAI_API_KEY` |
| OpenAI | gpt-6-luna | `outage-demo` | `http://127.0.0.1:9/v1` | `os.environ/OPENAI_API_KEY` |

`os.environ/OPENAI_API_KEY`: the gateway reads the key from its environment, so the key is not stored in its
database. `outage-demo` points at an address where nothing listens: a provider outage. In production the backup is
another provider or region.

## 4.2 Fallbacks — Settings → Router Settings → Fallbacks → Add Fallbacks

![fallbacks](images/G2_fallbacks.png)

Primary Model `gpt-6-luna` → Fallback Chain `gpt-6-luna-backup`; **+** for a second group: `outage-demo` →
`gpt-6-luna`; **Save All Configurations**. A fallback moves to another model group after the retries fail.
The same without the UI, then the check that it is stored (the row must list both fallbacks):
```bash
set -a && source .env && set +a
curl -s localhost:4000/config/update -H "Authorization: Bearer $LITELLM_MASTER_KEY" -H 'Content-Type: application/json' \
  -d '{"router_settings": {"fallbacks": [{"gpt-6-luna": ["gpt-6-luna-backup"]}, {"outage-demo": ["gpt-6-luna"]}]}}'
docker compose exec postgres psql -U agent -d litellm -tc 'select param_value from "LiteLLM_Config" where param_name = $$router_settings$$'
```

## 4.3 A virtual key — Virtual Keys → Create New Key

![create key](images/G3_create_key.png)

Key Name `agent-api-dev`; Models `gpt-6-luna` **and** `gpt-6-luna-backup` (a key that may not call the backup gets
no fallback: `403 … not available for this API key`); Optional Settings: Max Budget (USD) `0.05`, Reset Budget
`monthly`, Requests per minute Limit (RPM) `60`. **Create Key**; copy it, it is shown once.

<details><summary>Same without the UI</summary>

```bash
set -a && source .env && set +a
curl -s localhost:4000/key/generate -H "Authorization: Bearer $LITELLM_MASTER_KEY" -H 'Content-Type: application/json' \
  -d '{"key_alias": "agent-api-dev", "models": ["gpt-6-luna", "gpt-6-luna-backup"], "rpm_limit": 60, "max_budget": 0.05, "budget_duration": "30d"}'
```
</details>

## 4.4 The agent through the gateway

The shell variables win over `.env`, so the direct path keeps working:
```bash
OPENAI_BASE_URL=http://localhost:4000 OPENAI_API_KEY=sk-…virtual key… REASONING_EFFORT=low \
  MODEL_TIMEOUT_S=15 uv run python evals/experiment.py effort-low-gateway
uv run python evals/compare.py effort-low-timeout effort-low-gateway
```
```
                          effort-low-timeout  effort-low-gateway
latency p50 (s)                          7.1                 7.9
latency p95 (s)                         18.7                18.9
model $ / run                        0.00036             0.00036
```
The gateway adds no visible latency; the cost is the same. Its spend per key is in **Virtual Keys**.

## 4.5 Break it: 429, budget, fallback

**Rate limit.** A key with RPM `2`, three calls in a row:
```
200  200  429 Rate limit exceeded for api_key: 116a…abb0. Limit type: requests. Current limit: 2, Remaining: 0
```
**Budget.** A key with Max Budget `0.000001`: the first call passes, the next one gets
```
422 Budget has been exceeded! Key=demo-budget (sk-...1V5Q) Current cost: 3.3e-06, Max budget: 1e-06
```
Budgets are checked against the spend in Postgres: they need the database.

**Fallback.** A key `demo-fallback` with Models `outage-demo` and `gpt-6-luna`:
```bash
curl -s -D - localhost:4000/v1/chat/completions -H "Authorization: Bearer sk-…" -H 'Content-Type: application/json' \
  -d '{"model": "outage-demo", "messages": [{"role": "user", "content": "Say hi"}]}' | grep -i "x-litellm-attempted\|model-group\|overhead"
```
```
x-litellm-overhead-duration-ms: 4899.6949
x-litellm-model-group: gpt-6-luna
x-litellm-attempted-fallbacks: 1
```
The answer arrives; the failed attempts cost ≈ 5 s.

> [!WARNING]
> A limit that is too tight becomes your latency. With `rpm_limit: 30` and three runs at a time, the gateway answered
> `429`, the OpenAI SDK waited for the next minute and retried: that run took 70.8 s instead of ≈ 10 s. Size the
> limit from model calls per run × runs per minute.

**Spend.** **Virtual Keys** shows spend per key; **Logs** shows each request with status, cost and duration (a 429
is a `Failure` row):

![logs](images/G4_logs.png)

Cleanup: `docker compose --profile gateway down` (the volume stays: sessions and gateway keys).
