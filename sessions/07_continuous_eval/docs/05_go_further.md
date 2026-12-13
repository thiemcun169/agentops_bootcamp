# Go further (optional)

> [← back to the README](../README.md)

## Can the judge be trusted? Compare it with people

After a week of `daily-review`, **Scores → Analytics**: pick `answers_question` (judge, source EVAL) and `correct`
(people, source ANNOTATION). Langfuse matches the scores on the same observations and shows their agreement (Cohen's
kappa, F1 for boolean scores). Low agreement: read the runs where they disagree and fix the judge prompt (a new
evaluator version; active rules use the latest version automatically). Check each class: a judge that always says
"pass" agrees 90 % of the time when 90 % of runs pass.
[Score analytics](https://langfuse.com/docs/evaluation/scores/score-analytics) ·
[writing evaluators](https://langfuse.com/academy/evaluate/writing-evaluators)

## Alert on a score after each release

**Alerts → + New alert**: metric average `cites_sources`, environment `production`, over 1 hour, below 0.9 →
Slack or a webhook. Alerts fire on the aggregate over a window, not on each score. The Hobby plan includes 2 alerts.
[Alerts](https://langfuse.com/docs/observability/features/alerts)

## Score production on a schedule, with any Python package

Langfuse code evaluators allow only the standard library. A scheduled job can run the gate's own checks on yesterday's
production runs:
```bash
uv run python evals/score_production.py --hours 24
```
Run it from a scheduled workflow (`on: schedule`) next to `review_queue.py`.

## Trigger the gate when someone edits a prompt in the UI

Langfuse **prompt webhooks** fire when a version is created or a label moves. Point one at a GitHub
`repository_dispatch` (add it to `prompt-release.yml` `on:`) so every new version is gated without anyone typing its
number, or post label moves to Slack so nobody moves `production` silently. [Webhooks](https://langfuse.com/docs/prompt-management/features/webhooks-slack-integrations)

## Separate projects for production

One project with environments is the default (this lab). Use a separate project for production when only a few
people may see production data or move its labels: each project has its own members, API keys and data retention;
prompts and datasets are then copied between projects by a script or CI. A second self-hosted Langfuse is for
compliance (strict data separation), not for environments.
[FAQ](https://langfuse.com/faq/all/managing-different-environments) ·
[RBAC](https://langfuse.com/docs/administration/rbac) ·
[self-hosting deployment strategies](https://langfuse.com/self-hosting/security/deployment-strategies)

## A/B test two prompt versions on live traffic

Give the two versions the labels `prod-a` and `prod-b`, pick one at random per run, compare their scores by version.
Only after the gate has passed both. [A/B testing](https://langfuse.com/docs/prompt-management/features/a-b-testing)

