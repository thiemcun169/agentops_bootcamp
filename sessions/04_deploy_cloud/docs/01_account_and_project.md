# Part 1–2 · Account, billing, budget and APIs

> ⏱ ≈ 10 min · Console only · [← back to the README](../README.md)

All steps run in the browser at <https://console.cloud.google.com>. The screenshots come from a real lab project
(add `&hl=en` to any Console URL for the English UI). **Red numbered boxes** = what to look at or click, in order;
the list under each screenshot uses the same numbers.

---

## 1.1 Sign up and add a payment method

1. Open <https://cloud.google.com/free> → **Get started for free**, sign in with your Google account.
2. Add a card **in your own name**.
3. A new account gets **$300 of credit for 90 days**. Nothing is charged unless you click **Upgrade** yourself.

> [!WARNING]
> **Check your card before class.**
> - Not accepted: **prepaid** cards, **debit cards that need OTP**. **Virtual cards** are often rejected.
> - Google **holds** an amount to verify the card. With a Vietnamese card expect about **630 000 VND (≈ $25)**,
>   released after a few days to a few weeks. It is a hold, not a fee.
> - Some accounts must make a one-time **prepayment** instead; it becomes credit and is refunded at account closure if
>   unused. Billing → **Payment overview** shows a prepayment; a hold only appears as *pending* on your card statement.
> - Turn off VPN/proxy. If a card is declined, add another card; do not create new accounts.

**Billing → Payment method**

![payment method](images/A04_billing_payment_method.png)

1. The card that pays (digits hidden here).
2. **Add payment method**: a second card if the first is declined.

**Console home**

![console home](images/A01_console_home.png)

1. The free-trial credit left.
2. The **project ID**: you paste it into every gcloud command.

<sub>Sources: [payment methods](https://docs.cloud.google.com/billing/docs/how-to/payment-methods) ·
[free trial](https://docs.cloud.google.com/free/docs/free-cloud-features) ·
[sign-up problems](https://docs.cloud.google.com/support/docs/troubleshoot-signup)</sub>

---

## 1.2 Project and billing account

A **project** holds every resource of the lab. A **billing account** pays for one or more projects.

![project picker](images/A02_project_picker.png)

1. The project created for you and its ID: use it.
2. **New project**: only if you want a separate project for the course.

Billing → **Account management** lists the projects this billing account pays for:

![linked projects](images/A05_billing_linked_projects.png)

---

## 1.3 Budget: an email before money is spent

Billing → **Budgets & caps** → **Create new**.

**Step 1 · Define** → choose **Alerts only**.

> [!NOTE]
> *Spend cap enforcement* can pause Cloud Run or the Gemini API when the budget is used up, but never a VM or a disk,
> and it reacts with a delay. A spend cap counts the cost **before** credits and the free tier, so a cap close to 0
> pauses Cloud Run after the first requests, even though you pay nothing. Lifting it takes up to an hour to
> take effect.

**Step 2 · Scope**

![scope](images/A07_budget_scope.png)

1. Time range: **Monthly**.
2. Projects: your project (with one project linked, the Console keeps *All projects (1)*).
3. Services: all.

**Step 3 · Amount**

![amount](images/A08_budget_amount.png)

1. Budget type: **Specified amount**.
2. Target amount: about **$5** (VND: 130 000).

**Step 4 · Actions** → **Finish**

![actions](images/A09_budget_actions.png)

1. Thresholds **50 %, 90 %, 100 %** of *Actual* (the defaults).
2. Keep **Email alerts to billing admins and users**.

The budget appears in the list:

![budget list](images/A10_budget_list_after.png)

> [!IMPORTANT]
> A budget only **sends emails**. You stop spending yourself, by deleting or stopping resources (Part 8).

---

## 1.4 Free tier: the settings that keep the lab at $0

| Resource | Free every month | Lab setting | ⚠ Costs money if… |
|---|---|---|---|
| Cloud Run (request-based) | 180 000 vCPU-s · 360 000 GiB-s · 2 M requests | min 0, max 2 instances | min instances ≥ 1 |
| Compute Engine | 1 **e2-micro** (us-central1, us-west1, us-east1) | e2-micro, us-central1-a | bigger machine, other region, a 2nd VM |
| VM boot disk | 30 GB **Standard** | 30 GB Standard | *Balanced* (Console default) ≈ $0.10/GB-month |
| VM external IPv4 | — | removed after install | left on: $0.005/h ≈ $3.65/month |
| Artifact Registry | 0.5 GB | 1 image ≈ 94 MB | many pushes kept |
| Secret Manager | 6 active versions | 5 secrets | old versions kept |
| Cloud SQL | — | **not used** | db-f1-micro $0.0105/h, idle or not |

<sub>Sources: [free tier](https://docs.cloud.google.com/free/docs/free-cloud-features) ·
[Cloud Run](https://cloud.google.com/run/pricing) · [disks](https://cloud.google.com/compute/disks-image-pricing) ·
[IP](https://cloud.google.com/vpc/network-pricing) · [Cloud SQL](https://cloud.google.com/sql/pricing)</sub>

---

## 2.1 Enable the four APIs

Each Google Cloud service has an API that is **off** in a new project; until it is on, Console, gcloud and code are
refused. Enabling is free.

APIs & Services → **Library** → search the name → **Enable**:

| API | Used for |
|---|---|
| Cloud Run Admin API | run the agent |
| Compute Engine API | the Postgres VM, firewall, VPC network (takes 1–2 min) |
| Artifact Registry API | store the image |
| Secret Manager API | store keys and passwords |

| Before | After |
|---|---|
| ![enable](images/A11_api_library_cloudrun.png) | ![enabled](images/A12_api_cloudrun_enabled.png) |
| 1. **Enable** | Status: **Enabled** |

APIs & Services → **Enabled APIs & services** lists the four:

![enabled list](images/A13_apis_enabled_list.png)

---

## 2.2 gcloud on your machine

Install <https://cloud.google.com/sdk/docs/install>, or use **Cloud Shell** (the `>_` icon at the top of the Console:
gcloud and Docker are already there).

```bash
gcloud auth login                         # opens the browser; on a remote machine add --no-launch-browser
gcloud config set project <PROJECT_ID>
gcloud config set run/region us-central1
cp deploy/cloudrun.env.example deploy/cloudrun.env   # set PROJECT_ID inside
set -a && source deploy/cloudrun.env && set +a
```

<details>
<summary><b>gcloud equivalent of 2.1</b></summary>

```bash
gcloud services enable run.googleapis.com artifactregistry.googleapis.com \
  secretmanager.googleapis.com compute.googleapis.com
gcloud services list --enabled --filter="name~(run|artifactregistry|secretmanager|compute)"
```
</details>

🤖 With a coding agent: [ai_assistant.md](ai_assistant.md) → prompt **Part 2**.

---

**Next →** [Part 3 · PostgreSQL on a VM](02_postgres_vm.md)
