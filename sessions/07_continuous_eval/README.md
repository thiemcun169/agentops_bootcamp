# Session 04 — Deploying the Agent to Google Cloud

## Goal

The Session 03 image runs on **Google Cloud** behind a public HTTPS URL, at no cost:

![architecture](docs/images/b4_lab_architecture.png)

- **Cloud Run** runs the agent API (stateless, scales to 0).
- A free-tier **Compute Engine VM** (e2-micro) runs PostgreSQL with **no public IP**; Cloud Run reaches it through the
  VPC network (Direct VPC egress), over TLS. The firewall allows only Postgres from the subnet and SSH through IAP.
- **Artifact Registry** stores the image, **Secret Manager** the keys, and the service runs as its own **service
  account**.
- Because the URL is public and the model key is yours, the app gets **accounts** (sign-up with an invite code, sign-in)
  and **daily run quotas**.

Every step can be done in the **Console** (screenshots), with **gcloud** (collapsed blocks), or by a **coding agent**
using Google's official skills ([docs/ai_assistant.md](docs/ai_assistant.md)).

## Lab (≈ 60 min)

| ⏱ | Part | Guide |
|---|---|---|
| 0–10 | **1–2** · Account, card, budget, free tier, APIs, gcloud | [01 · Account and project](docs/01_account_and_project.md) |
| 10–22 | **3** · PostgreSQL on an e2-micro VM, no public IP | [02 · Postgres VM](docs/02_postgres_vm.md) |
| 22–47 | **4–6** · Image, secrets, service account, deploy, sign up | [03 · Deploy to Cloud Run](docs/03_deploy_cloud_run.md) |
| 47–60 | **7–8** · Bad revision, logs, rollback, limits, cost, cleanup | [04 · Operate and clean up](docs/04_operate_and_cleanup.md) |
| optional | Internal app (IAP), custom domain, production sizing, security checks | [05 · Going further](docs/05_production.md) |

> [!TIP]
> Every guide reads the same way: a Console screenshot with **red numbered boxes**, a numbered list underneath with
> the same numbers, then the **gcloud equivalent** in a collapsed block.

Names used everywhere: region `us-central1` (zone `us-central1-a`), VM `agent-pg-vm`, repository `agentops`, service
`agent-api`, service account `agent-api-runtime`, secrets `openai-api-key`, `tavily-api-key`, `db-password`,
`jwt-secret`, `invite-code`.

## Changes from Session 03

| What | Why |
|---|---|
| Accounts: `POST /auth/signup` (invite code, `MAX_USERS`), `POST /auth/token` (JWT), passwords as Argon2 hashes; `data/users.json` and its demo tokens are gone | the demo tokens are public in this repository; on a public URL they would spend your key |
| `POST /auth/logout` revokes every token of the user; 5 wrong passwords lock a username for 15 min (`429`) | a JWT stays valid until it expires unless the server can refuse it; stops password guessing |
| `DB_SSLMODE` (`prefer` locally, `require` on Cloud Run) | the database password crosses the network encrypted |
| Daily quotas per user and for everyone (`RUNS_PER_USER_PER_DAY`, `RUNS_PER_DAY`), counted in Postgres, `429` + `Retry-After`; `GET /v1/me` shows them | a cap on the bill even if many people use the URL |
| `/v1/info` returns `revision` (`K_REVISION`, set by Cloud Run) | see which revision answered |
| Dockerfile `HEALTHCHECK` reads `PORT` | Cloud Run sets `PORT=8080` |
| Security headers (`nosniff`, `DENY` framing, `same-origin` referrer) | the UI is on the internet |
| `deploy/`: `cloudrun.env.example`, `postgres-vm-startup.sh` | names for gcloud; the VM's startup script |
| `compose.yaml`, `.env`: unchanged from Session 03 (one `.env` with the keys and `POSTGRES_PASSWORD`) | local runs work as before; on Cloud Run the same names come from Secret Manager |

The UI is the same as Session 03: it detects the accounts and shows **Create account / Sign in** instead of a token
field. Sessions are listed in the sidebar with their id; a refresh reopens the current one.

## Before class

1. A Google account and a **Visa/Mastercard in your own name** (no prepaid or virtual card). Sign up at
   <https://cloud.google.com/free>; a Vietnamese card is held about 630 000 VND for verification (Part 1.1).
2. gcloud: <https://cloud.google.com/sdk/docs/install>, then `gcloud auth login`. No Docker or gcloud locally? Use
   **Cloud Shell** in the Console.
3. In this folder:
   ```bash
   export UV_PROJECT_ENVIRONMENT=venvAO04 && uv sync --frozen
   uv run pytest -q                                   # 36 passed (no key, no Docker, no cloud)
   docker build --platform linux/amd64 -t agent-api:0.4.0 .
   ```
4. `cp deploy/cloudrun.env.example deploy/cloudrun.env`, set `PROJECT_ID` (and `DB_HOST` after Part 3), then in each
   new terminal: `set -a && source deploy/cloudrun.env && set +a`.

Run it locally first if you like, with the `.env` of Session 03 (keys and `POSTGRES_PASSWORD`):
`docker compose up -d --build`, open <http://localhost:8000/ui>, create an account (no invite code unless you set
`INVITE_CODE` in `.env`).

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Card declined at sign-up | prepaid, virtual or OTP debit card; use another card in your name, VPN off |
| Revision fails: `JWT_SECRET is required when APP_ENV=prod` | add the `jwt-secret` secret as `JWT_SECRET` |
| Revision fails: `PoolTimeout … connection failed` | `DB_HOST` wrong, VPC egress missing, or firewall / `pg_hba.conf` does not allow 10.128.0.0/20 |
| Log: `no pg_hba.conf entry … no encryption` | `DB_SSLMODE=require` missing on the service: the VM accepts only TLS |
| Console **SSH** to the VM times out | firewall rule `allow-ssh-from-iap` (tcp:22 from 35.235.240.0/20) missing |
| Sign-in `429 Too many failed sign-ins` | 5 wrong passwords for that username: wait 15 min (`Retry-After`) |
| Revision fails: `Permission denied on secret` | grant **Secret Manager Secret Accessor** to `agent-api-runtime` on that secret |
| `exec format error` in the logs | image built on Apple Silicon without `--platform linux/amd64` |
| Sign-up `403` | wrong invite code, or `MAX_USERS` reached |
| Run `429 Daily limit reached` | quota used up; resets at 00:00 UTC, or raise the variables and Redeploy |
| Run `502` | read the log line with the same `request_id` (Part 7.2): expired key or wrong `MODEL` |
| The bill is not 0 | Billing → Reports by service: external IP on the VM, Balanced disk, min instances ≥ 1, a second VM |

## References

- Cloud Run: <https://docs.cloud.google.com/run/docs/overview/what-is-cloud-run> ·
  container contract <https://docs.cloud.google.com/run/docs/container-contract> ·
  Direct VPC egress <https://docs.cloud.google.com/run/docs/configuring/vpc-direct-vpc>
- Compute Engine: <https://docs.cloud.google.com/compute/docs/instances>
- Free tier: <https://docs.cloud.google.com/free/docs/free-cloud-features> ·
  budgets and spend caps <https://docs.cloud.google.com/billing/docs/how-to/budgets-spend-caps>
- FastAPI OAuth2 with JWT: <https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/>
- Google Agent Skills: <https://github.com/google/skills>
