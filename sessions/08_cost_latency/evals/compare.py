"""Pull the numbers of experiment runs from Langfuse and print them side by side (nothing is computed from local files).

    uv run python evals/compare.py baseline effort-low

Two Metrics API queries per run, filtered on the run's tag (evals/experiment.py tags every trace with its run name):
- the observation that wraps one case (`experiment-item-task`): how many runs, how many failed, latency p50 and p95;
- every observation by name: cost and count of model calls (ChatOpenAI) and searches (tavily-search).
For production traffic use the same queries with the service's root observation (`agent-run`) and a filter on
environment or release instead of the tag.
https://langfuse.com/docs/metrics/features/metrics-api
"""
import json
import sys
from datetime import datetime, timedelta, timezone

from langfuse import get_client

from research_assistant.core.config import get_settings
from research_assistant.core.langfuse import init_langfuse


RUN = "experiment-item-task"  # the observation the experiment runner opens around one case


def query(tag: str, dimensions: list, metrics: list, name: str | None = None) -> list[dict]:
    now = datetime.now(timezone.utc)
    filters = [{"column": "tags", "operator": "any of", "value": [tag], "type": "arrayOptions"}]
    if name:
        filters.append({"column": "name", "operator": "=", "value": name, "type": "string"})
    q = {"view": "observations", "dimensions": dimensions, "metrics": metrics, "filters": filters,
         "fromTimestamp": (now - timedelta(days=30)).isoformat(), "toTimestamp": now.isoformat()}
    return get_client().api.metrics.metrics(query=json.dumps(q)).data


def summary(tag: str) -> dict:
    root = query(tag, [], [{"measure": "count", "aggregation": "count"}, {"measure": "latency", "aggregation": "p50"},
                           {"measure": "latency", "aggregation": "p95"}], name=RUN)[0]
    by_name = {r["name"]: r for r in query(tag, [{"field": "name"}], [{"measure": "count", "aggregation": "count"},
                                           {"measure": "totalCost", "aggregation": "sum"}])}
    levels = {r["level"]: r["count_count"] for r in query(tag, [{"field": "level"}],
                                                          [{"measure": "count", "aggregation": "count"}], name=RUN)}
    runs = root["count_count"] or 1
    model, search = by_name.get("ChatOpenAI", {}), by_name.get("tavily-search", {})
    return {"runs": root["count_count"], "failed runs": levels.get("ERROR", 0), "latency p50 (s)": round(root["p50_latency"] / 1000, 1),
            "latency p95 (s)": round(root["p95_latency"] / 1000, 1),
            "model calls / run": round(model.get("count_count", 0) / runs, 1),
            "searches / run": round(search.get("count_count", 0) / runs, 1),
            "model $ / run": round(model.get("sum_totalCost", 0) / runs, 5),
            "search $ / run": round(search.get("sum_totalCost", 0) / runs, 4)}


if __name__ == "__main__":
    init_langfuse(get_settings())
    tags = sys.argv[1:] or ["baseline"]
    rows = {t: summary(t) for t in tags}
    width = max(len(t) for t in tags) + 2
    print("".ljust(20) + "".join(t.rjust(max(width, 12)) for t in tags))
    for key in next(iter(rows.values())):
        print(key.ljust(20) + "".join(str(rows[t][key]).rjust(max(width, 12)) for t in tags))
