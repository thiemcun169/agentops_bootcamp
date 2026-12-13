"""Daily triage: put yesterday's production runs that need a human look into the annotation queue `daily-review`.

    uv run python evals/review_queue.py [--hours 24] [--sample 3]

The first run creates the score config `correct` (Boolean) and the queue. Then it queues every run that failed
(level ERROR) or that an online evaluator scored false, plus a few random runs the evaluators passed: those show
whether the judge misses failures. Reviewers label them in Langfuse
(Annotation Queues), and Score Analytics compares their labels with the judge's.
https://langfuse.com/docs/evaluation/evaluation-methods/annotation-queues
"""
import argparse
import json
import random
from datetime import datetime, timedelta, timezone

from langfuse import get_client

from research_assistant.core.config import get_settings
from research_assistant.core.langfuse import init_langfuse

QUEUE = "daily-review"
EVALUATORS = ["cites_sources", "answers_question"]  # the online evaluators of Part 2

parser = argparse.ArgumentParser()
parser.add_argument("--hours", type=int, default=24)
parser.add_argument("--sample", type=int, default=3, help="runs the evaluators passed, picked at random")
args = parser.parse_args()
since = datetime.now(timezone.utc) - timedelta(hours=args.hours)

init_langfuse(get_settings())
api = get_client().api
queue = next((q for q in api.annotation_queues.list_queues().data if q.name == QUEUE), None)
if queue is None:  # first run: the score reviewers set (`correct`) and the queue that collects the runs
    config = next((c for c in api.score_configs.get().data if c.name == "correct"), None) or api.score_configs.create(
        name="correct", data_type="BOOLEAN", description="Reviewer: the answer gives what the question asks, with sources.")
    queue = api.annotation_queues.create_queue(name=QUEUE, score_config_ids=[config.id],
                                               description="Runs flagged by the online evaluators, plus a random sample.")
    print(f"created score config 'correct' (Boolean) and annotation queue {QUEUE!r}")

runs = {o.id: o for page in get_client().iter_observation_pages(
    name="agent-run", environment="production", from_start_time=since, fields="core,basic,io") for o in page.data}
flagged = {o_id: "ERROR" for o_id, o in runs.items() if o.level == "ERROR"}
for name in EVALUATORS:
    for s in api.scores.get_many(name=name, environment="production", data_type="BOOLEAN", value="false",
                                 from_timestamp=since, fields="core,subject", limit=100).data:
        if s.subject and s.subject.id in runs:  # the score's subject is the agent-run observation
            flagged.setdefault(s.subject.id, f"{name} = false")
passed = sorted(set(runs) - set(flagged))
sampled = {o_id: "random sample" for o_id in random.sample(passed, min(args.sample, len(passed)))}

already = {i.object_id for i in api.annotation_queues.list_queue_items(queue.id, limit=100).data}
for o_id, why in {**flagged, **sampled}.items():
    if o_id not in already:
        api.annotation_queues.create_queue_item(queue.id, object_id=o_id, object_type="OBSERVATION")
    question = json.loads(runs[o_id].input or "{}").get("question", "")
    print(f"{'=' if o_id in already else '+'} {why:22} trace {runs[o_id].trace_id[:8]} | {str(question)[:58]}")
for o_id in flagged:  # the full trace id is what add_from_trace.py needs
    print(f"keep it as a case: uv run python evals/add_from_trace.py {runs[o_id].trace_id} --must-search --must-cite")
print(f"{len(runs)} production runs since {since:%Y-%m-%d %H:%M} UTC · {len(flagged)} flagged · "
      f"{len(sampled)} sampled · queue {QUEUE}")
