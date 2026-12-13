# Part 1 · The cost of a run, in Langfuse

> ⏱ ≈ 12 min · [← back to the README](../README.md)

A run costs **model calls** (tokens × the model's price) **plus paid tool calls** (here Tavily: 1 credit per search,
$0.008 per credit after the 1 000 free credits of a month). Langfuse shows both in one trace if you record the tool
call with its usage and tell Langfuse the price.

## 1.1 Price the search API — Settings → Models → Add Model Definition

![model definition](images/L1_models_add_form.png)

1. **Model Name** `tavily-search`
2. **Match pattern** `(?i)^tavily-search$` (the UI fills in a pattern from the name; check it)
3. **Prices**: replace the `input`/`output` rows with one row, Usage type `search_credits`, Price per unit `0.008`

Langfuse already has definitions for OpenAI models (`gpt-6-luna`: input $0.10, cached input $0.01, output $0.50 per
1M tokens). A price change applies to new observations only.

## 1.2 Record the paid call — `agent/tools.py`

Langfuse keeps a cost only on observations of type **generation** (or embedding): a tool span drops it. So the
Tavily call is wrapped in a generation named after the model definition, with its usage:

```python
with get_client().start_as_current_observation(as_type="generation", name="tavily-search",
                                               model="tavily-search", input={"query": query}) as obs:
    response = client.search(query, max_results=settings.max_search_results, include_usage=True)
    obs.update(usage_details={"search_credits": response["usage"]["credits"]})
```
The code reports **usage**; the **price** lives in Langfuse. Any paid API (OCR, maps, another model) works the same
way: a definition with its unit price, and the call recorded with its usage.

## 1.3 One run, one trace

Start the service (`docker compose up -d --build`), open <http://localhost:8000/ui>, ask
*"What capacity factor do offshore wind farms reach?"*, then Langfuse → **Tracing** → the newest `agent-run`:

![trace with search cost](images/L2_trace_cost.png)

1. The trace header: total latency and total cost (models + searches).
2. `ChatOpenAI`: tokens and cost of one model call.
3. `tavily-search` under `web_search`: 1 search credit, $0.008.

In the baseline experiment of Part 3 (16 questions), a run made 3.8 model calls for **$0.00058** and 3.4 searches for
**$0.027**: once the free credits are used, the searches cost ~45× the model.
