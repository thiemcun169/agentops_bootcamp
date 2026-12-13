# Part 7–8 · Logs, rollback, limits, cost and cleanup

> ⏱ ≈ 12 min · [← back to the README](../README.md)

---

## 7.1 Break it: a revision with a wrong model

`agent-api` → **Containers** → *Variables & Secrets* → **Add variable** `MODEL` = `openai:gpt-6-lunax` → **Redeploy**.
Then ask a question in the UI.

| What you see | Why |
|---|---|
| `/health` stays 200, the bad revision gets 100 % of traffic | the model is only called during a run, so the probes pass |
| The run ends with *Bad Gateway: The model provider failed to answer. (request_id 15284c0a27e0)* | the provider rejects the model name |
| Your earlier sessions are still in the sidebar | sessions live in Postgres, not in the instance |

---

## 7.2 Find the cause in the logs

`agent-api` → **Observability** → **Logs** → filter by the request id:

![logs](images/B21_run_logs.png)

1. The app's own log line for that request:

```text
ERROR research_assistant.api.routers.runs request_id=15284c0a27e0 user_id=alice … |
run 2bc5e8fb failed: 502 OpenAIModelNotFoundError('Error code: 404 - The model `gpt-6-lunax` does not exist …')
```

The same search in **Logging → Logs Explorer** (the lines are joined with AND):

![logs explorer](images/B22b_logs_explorer_textpayload.png)

1. The query:
   ```text
   resource.type="cloud_run_revision"
   resource.labels.service_name="agent-api"
   textPayload:"OpenAIModelNotFoundError"
   ```
2. The matching line.

> [!NOTE]
> `severity>=ERROR` finds nothing here: the app prints plain text, so every line has severity *Default*. Search the
> text or the request id. JSON logs with a `severity` field come in Session 06.

---

## 7.3 Roll back by moving traffic

The previous revision still exists: nothing is rebuilt or pushed.

**Revision History**

![revisions](images/B19_run_revisions.png)

1. The previous, good revision.
2. The bad revision.

**Manage traffic** → **Send all traffic to one revision** → the good revision → **Save**

![traffic](images/B20_run_manage_traffic.png)

```bash
gcloud run services update-traffic agent-api --to-revisions=agent-api-00002-jkt=100    # same as the Console steps
```

Then delete the `MODEL` variable, **Redeploy**, and **Manage traffic** → **Send all traffic to the latest revision**
(`--to-latest`).

> [!WARNING]
> Until you switch back to *latest*, every new revision gets **0 %** of the traffic, because you pinned it by hand.

---

## 8.1 Limits that protect your key

The URL is public and the OpenAI and Tavily keys are yours. Five layers, from the app outwards:

| Layer | Setting | What it stops |
|---|---|---|
| 👤 Accounts | `INVITE_CODE`, `MAX_USERS=20` | strangers creating accounts |
| 🔐 Sign-in | 5 wrong passwords for one username → that username waits 15 min (**429**); **Sign out** revokes every token of the user | password guessing; a copied token after sign-out |
| 🔢 Daily quotas | `RUNS_PER_USER_PER_DAY=10`, `RUNS_PER_DAY=30` (UTC day, counted in Postgres) | one user or everyone together running without end: run 11 gets **429** + `Retry-After` |
| ☁️ Cloud Run | max **2** instances · question ≤ 2000 characters · run ≤ 120 s | load and the cost of one request |
| 💳 Providers | OpenAI: separate project → Project settings → **Limits** → monthly limit + **Enforce a hard limit** · Tavily: free plan (1,000 searches/month) | a bill above your limit, even with a bug in the app |

To change a quota: **Containers** → add/edit the variable → **Redeploy** (no rebuild). Raise quotas only together with
the provider limits: 30 runs × ~3 searches ≈ 90 searches a day, which uses up the free Tavily plan in about 11 days.

<sub>Sources: [OpenAI spend limits](https://developers.openai.com/api/docs/guides/spend-limits) ·
[Cloud Run max instances](https://docs.cloud.google.com/run/docs/configuring/max-instances)</sub>

---

## 8.2 What it costs

Billing → **Reports** → *Group by (Service)*, *Time range (Current month)*. Charges appear up to a day later.

![billing reports](images/B24_billing_reports.png)

> [!NOTE]
> **Why does the VM form estimate $6.11 a month?** The estimate uses list prices. The free tier is subtracted on the
> **bill**: the e2-micro line shows under *Usage cost*, the same amount under *Other savings*, subtotal $0.
> The free tier counts **hours**: one e2-micro for the whole month, per billing account. A second VM, a bigger machine,
> a Balanced disk or an external IP are billed.
> ([free tier](https://docs.cloud.google.com/free/docs/free-cloud-features))

---

## 8.3 Keep or delete

**Between sessions:** keep everything. Cloud Run costs nothing at 0 instances, the e2-micro is free, and Session 05
deploys to this service again.

**At the end of the course:**

```bash
gcloud run services delete agent-api --region=us-central1
gcloud compute instances delete agent-pg-vm --zone=us-central1-a       # deletes its boot disk too
gcloud compute firewall-rules delete allow-postgres-from-subnet allow-ssh-from-iap
gcloud artifacts repositories delete agentops --location=us-central1
for s in openai-api-key tavily-api-key db-password jwt-secret invite-code; do gcloud secrets delete $s --quiet; done
gcloud iam service-accounts delete $SA_EMAIL
gcloud run services list && gcloud compute instances list && gcloud compute disks list   # all empty
```

Or shut down the whole project: IAM & Admin → **Settings** → **Shut down** (deleted after 30 days). Keep the budget.

🤖 With a coding agent: [ai_assistant.md](ai_assistant.md) → prompts **Part 7** and **Part 8**.

---

**Optional →** [Going further · internal app, custom domain, production sizing](05_production.md)
