# Going further · who can open it, a domain, production sizing

> Optional · [← back to the README](../README.md)

Everything in Parts 1–8 stays free. Each option below costs money or adds work; read the cost line before you
enable it.

## Public app or internal app

A `*.run.app` URL with **Allow public access** can be opened by **anyone on the internet** who has or guesses the
URL. It is not a secret link. What protects your keys is the app: sign-in, invite code, quotas (Part 8.1).

| You want | Set | Who gets in |
|---|---|---|
| A public demo, students sign up themselves | Allow public access + `INVITE_CODE` + quotas (the lab setup) | anyone with the code, up to `MAX_USERS` |
| Anyone may sign up | Allow public access, `INVITE_CODE` empty, low `MAX_USERS` and quotas | anyone, until the account cap |
| An internal tool for named people | **Security** → **Require authentication** → **Identity-Aware Proxy (IAP)**, then grant each person or group the role *IAP-secured Web App User* (`roles/iap.httpsResourceAccessor`) | only those Google accounts; others are stopped by Google sign-in before the container. Keep the app sign-in too: it separates their sessions |

![security tab](images/B17_run_edit_security.png)

gcloud: `gcloud run services update agent-api --iap` and grant `roles/run.invoker` to
`service-<PROJECT_NUMBER>@gcp-sa-iap.iam.gserviceaccount.com`
([IAP for Cloud Run](https://docs.cloud.google.com/run/docs/securing/identity-aware-proxy-cloud-run)).

---

## Your own domain

| Option | Cost | Note |
|---|---|---|
| **Cloud Run domain mapping** (service → **Domain mappings**) | no separate fee in the docs | Preview, "not production-ready"; supported in us-central1; managed certificate only |
| **Firebase Hosting** in front of the service | low (Firebase pricing) | also serves static files; Firebase terms apply |
| **Global external Application Load Balancer** | billed per hour for the forwarding rule, plus traffic | the production option: own certificates, Cloud CDN, Cloud Armor |

For a domain mapping: verify the domain in Search Console, add the mapping, then create the DNS records the Console
shows at your registrar. Certificates take up to about an hour
([custom domains](https://docs.cloud.google.com/run/docs/mapping-custom-domains)).

---

## From lab to production

The lab is already production-shaped where it costs nothing: image by digest, secrets in Secret Manager, its own
service account, no public IP on the database, two firewall rules, TLS to Postgres, sign-in lockout and quotas. What
is left costs money or work:

| Lab (free) | Production choice | Why, and the cost |
|---|---|---|
| Postgres on an e2-micro VM, no backup | cheapest: a **snapshot schedule** on the disk | restore after a mistake or a broken disk; incremental, billed per GB stored (cents for this database) |
| you install and patch Postgres yourself | **Cloud SQL for PostgreSQL** (private IP) | managed backups, point-in-time recovery, high availability, patching. db-f1-micro $0.0105/hour (≈ $7.7/month) even when idle; db-g1-small $0.035/hour; HA doubles it ([pricing](https://cloud.google.com/sql/pricing)) |
| `DB_SSLMODE=require` with the VM's self-signed certificate | `verify-full` with your own CA certificate (or Cloud SQL's server CA) | `require` encrypts but does not prove the server is yours |
| the `default` network | a custom VPC network with only the subnets you use | nothing allowed by default rules you did not write |
| min instances 0 (cold starts) | min instances 1 | no cold start; the idle instance is billed all month ([pricing](https://cloud.google.com/run/pricing)) |
| max instances 2 | raise with traffic, together with the database size and the quotas | each instance opens up to 10 database connections |
| quotas and sign-in lockout in the app | plus a per-IP rate limit at a load balancer (Cloud Armor) | stops a flood before it reaches the app; billed per hour plus per request. The lockout alone can be abused: anyone who knows a username can keep it locked by sending wrong passwords |
| one JWT secret, tokens revoked by sign-out | rotate `jwt-secret` (new version + redeploy) when a person leaves or it may have leaked | every token ever issued stops working at once |
| plain-text logs | JSON logs with severity and trace id | Session 06 |

Raise one thing at a time and watch Billing → Reports the next day.

---

## Other services on the VM

The VM is an ordinary Linux machine in the same VPC, so other internal services can run on it and Cloud Run reaches
them the same way (internal IP, a firewall rule per port, no public IP). Size it for the service:

- small things (Redis for a cache, a cron job) fit on the e2-micro next to Postgres;
- **Langfuse self-hosted** (Session 06–07 tooling) needs Postgres, ClickHouse, Redis and blob storage; its Docker
  Compose guide asks for **at least 4 cores, 16 GiB memory, 100 GiB disk** and says Compose is for testing only. That
  is a paid VM (an e2-standard-4 class machine), far outside the free tier. For the course, Langfuse Cloud's free plan
  is cheaper ([Langfuse self-hosting](https://langfuse.com/self-hosting/deployment/docker-compose)).

---

## Security checks done on this code

Run them before you share the repository or the URL:
```bash
uvx bandit -q -r src -ll                                             # Python code: no finding
uv export --frozen --no-dev --no-hashes | grep -v '^-e' > /tmp/req.txt && uvx pip-audit -r /tmp/req.txt   # dependencies
docker run --rm -v "$PWD:/repo" zricethezav/gitleaks:v8.24.3 git /repo        # secrets in the git history
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:0.58.1 image --severity HIGH,CRITICAL --ignore-unfixed agent-api:0.4.0
git check-ignore -v .env deploy/cloudrun.env                         # each line must print a .gitignore rule
```
What they found and what was done:
- pip-audit: `dnspython 2.9.1` had a known vulnerability → upgraded to 2.9.2 in `uv.lock`. `orjson 3.13.0` (pulled in
  by LangGraph's checkpointer) has four advisories with **no fixed release yet**: 3.13.0 is the newest. Upgrade
  (`uv lock --upgrade-package orjson`) and redeploy as soon as one ships; run pip-audit again before each release.
- gitleaks: only the demo `Authorization: Bearer …` lines of the READMEs (no real key).
- trivy: the pinned `python:3.12-slim` digest was updated; the remaining HIGH findings (OpenSSL, zstd) are fixed in
  Debian but not yet in the upstream image. Rebuild when it is: Session 05 runs this scan in CI.
- In the code: passwords stored as Argon2 hashes, the same answer and timing for an unknown user and a wrong password,
  5 wrong passwords lock a username for 15 minutes (known or not, so the lock does not reveal which names exist),
  tokens signed, expiring after 12 hours and revoked by sign-out, the user taken from the token (never from the body),
  sessions filtered by owner in SQL, TLS to the database, `X-Content-Type-Options`, `X-Frame-Options` and
  `Referrer-Policy` headers, no key in the image or in the service config.
