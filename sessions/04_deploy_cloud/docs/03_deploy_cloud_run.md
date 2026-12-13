# Part 4–6 · Image, secrets and the Cloud Run deploy

> ⏱ ≈ 25 min · [← back to the README](../README.md)

---

## 4. Push the image to Artifact Registry

The only step that needs Docker on your machine (no Docker: use **Cloud Shell**). Build for `linux/amd64`; it matters
on a Mac with Apple Silicon.

```bash
docker build --platform linux/amd64 -t agent-api:0.4.0 .
gcloud artifacts repositories create agentops --repository-format=docker --location=us-central1
gcloud auth configure-docker us-central1-docker.pkg.dev
docker tag agent-api:0.4.0 $IMAGE && docker push $IMAGE
IMAGE_DIGEST=$(gcloud artifacts docker images describe $IMAGE --format='value(image_summary.fully_qualified_digest)')
echo $IMAGE_DIGEST       # …/agentops/agent-api@sha256:…   ← deploy this
```

Artifact Registry → `agentops` → `agent-api`:

![artifact registry](images/B08_ar_repo_image.png)

1. Tag `0.4.0`: it moved to the newest push.
2. Digest `7365b6639f6c`: the image the tag points to now. The first image, still run by revision 1, lost its tag.

> [!IMPORTANT]
> A **tag** moves with every push; a **digest** (`sha256:…`) is the hash of the content and never changes.
> Deploy by digest, so a revision always runs the image you tested.

---

## 5. Secrets and the service account

### 5.1 Secrets

Security → **Secret Manager** → **Create secret**. Values never go into the image, git, or a command line.

| Secret | Value | Becomes |
|---|---|---|
| `openai-api-key` | your OpenAI key (best: a separate OpenAI project with a hard spend limit, Part 8) | `OPENAI_API_KEY` |
| `tavily-api-key` | your Tavily key | `TAVILY_API_KEY` |
| `db-password` | created in Part 3 | `POSTGRES_PASSWORD` |
| `jwt-secret` | `openssl rand -hex 32` | `JWT_SECRET`: signs sign-in tokens |
| `invite-code` | a word you give your users, e.g. `cole-7f3a` | `INVITE_CODE`: needed to create an account |

![secret list](images/B09_secret_manager_list.png)

1. The five secrets.

A secret has **versions**. The service pins one version number (Part 6): Cloud Run reads it into an environment
variable when an instance **starts**, so a new version is used only after a redeploy.

![versions](images/B10_secret_versions.png)

1. Version 2: **Enabled**, used by the service.
2. Version 1: **Destroyed** (the old, expired key).

> [!TIP]
> **Changing a key** (expired, leaked, or every few months):
> 1. **+ New version** with the new value.
> 2. Service → **Edit & deploy new revision** → *Variables & Secrets* → that secret → version **2** → **Deploy**.
> 3. Check the app, then **Disable** version 1 (reversible). **Destroy** it once no revision you may roll back to
>    uses it: such a revision can no longer start. A leaked key is revoked at the provider (OpenAI, Tavily) at once.
>
> `latest` instead of a number would pick up new versions silently and make a rollback run a different key: pin it
> ([Cloud Run secrets](https://docs.cloud.google.com/run/docs/configuring/services/secrets)).

### 5.2 Service account

IAM & Admin → **Service accounts** → **Create service account** `agent-api-runtime`, with **no** project role.
Then on **each** secret: **Permissions** → **Grant access**:

| Field | Value |
|---|---|
| New principals | `agent-api-runtime@<PROJECT_ID>.iam.gserviceaccount.com` |
| Role | **Secret Manager Secret Accessor** |

![secret permissions](images/B11_secret_permissions.png)

> [!WARNING]
> Without its own service account, Cloud Run runs as the Compute Engine default service account, which has broad
> access to the whole project.

<details>
<summary><b>gcloud equivalent of Part 5</b></summary>

```bash
set -a && source .env && set +a          # your keys; nothing is printed
printf %s "$OPENAI_API_KEY" | gcloud secrets create openai-api-key --data-file=-
printf %s "$TAVILY_API_KEY" | gcloud secrets create tavily-api-key --data-file=-
openssl rand -hex 32 | tr -d '\n' | gcloud secrets create jwt-secret --data-file=-
printf %s "cole-$(openssl rand -hex 4)" | gcloud secrets create invite-code --data-file=-
gcloud iam service-accounts create agent-api-runtime --display-name="Agent API runtime"
for s in openai-api-key tavily-api-key db-password jwt-secret invite-code; do
  gcloud secrets add-iam-policy-binding $s --member=serviceAccount:$SA_EMAIL \
    --role=roles/secretmanager.secretAccessor
done
gcloud secrets versions access latest --secret=invite-code; echo     # the code you hand out

# replacing a key later
printf %s "$NEW_KEY" | gcloud secrets versions add openai-api-key --data-file=-
gcloud run services update agent-api --update-secrets=OPENAI_API_KEY=openai-api-key:2
gcloud secrets versions destroy 1 --secret=openai-api-key
```
</details>

---

## 6. Deploy to Cloud Run

Cloud Run → **Deploy container** → **Service**.

![create form](images/B12_run_create_form.png)

1. Container image URL → **Select** → the digest from Part 4.
2. Billing: **Request-based** (pay only while a request runs).
3. Authentication: **Allow public access**. The app has its own sign-in; for an internal app see
   [Going further](05_production.md#public-app-or-internal-app).

> [!CAUTION]
> The region defaults to **europe-west1**. Choose **us-central1**, where the VM is.

Open the sections further down the form and fill them in:

### Container

![container](images/B13_run_edit_container.png)

1. Container image URL: the digest
2. Container port: `8080`
3. Memory `512 MiB`, CPU `1`

![probes](images/B13b_run_edit_probes.png)

1. Startup probe: HTTP `/ready`, period 5 s, timeout 3 s, failure threshold 12
2. Liveness probe: HTTP `/health`

### Variables & Secrets

![variables](images/B14_run_edit_variables_secrets.png)

1. **Environment variables**

   | Name | Value |
   |---|---|
   | `APP_ENV` | `prod` |
   | `CHECKPOINTER` | `postgres` |
   | `DB_HOST` | the VM's internal IP, e.g. `10.128.0.2` |
   | `FORWARDED_ALLOW_IPS` | `*` |
   | `DB_SSLMODE` | `require` |

2. **Secrets exposed as environment variables** (pin a version number)

   | Name | Secret |
   |---|---|
   | `OPENAI_API_KEY` | `openai-api-key` |
   | `TAVILY_API_KEY` | `tavily-api-key` |
   | `POSTGRES_PASSWORD` | `db-password` |
   | `JWT_SECRET` | `jwt-secret` |
   | `INVITE_CODE` | `invite-code` |

### Networking · Security · Scaling

| Networking | Security |
|---|---|
| ![networking](images/B16_run_edit_networking.png) | ![security](images/B17_run_edit_security.png) |
| **Connect to a VPC for outbound traffic** → **Send traffic directly to a VPC** → network `default`, subnet `default` → **Route only requests to private IPs to the VPC** | Service account: `agent-api-runtime` |

![scaling](images/B17b_run_edit_scaling.png)

1. Minimum number of instances: **0**
2. Maximum number of instances: **2**

Click **Create**. About a minute later the service page shows the URL:

![service](images/B18_run_service_overview.png)

<details>
<summary><b>Why these values</b></summary>

| Setting | Reason |
|---|---|
| Port 8080 | Cloud Run sends requests to `PORT`; `fastapi run` reads it |
| Startup `/ready` | traffic only after the agent and the database answer (timeout 3 s: `/ready` waits up to 2 s for Postgres) |
| Liveness `/health` | calls nothing, so a slow database does not restart every instance |
| Direct VPC egress, private IPs only | 10.x.x.x goes to the VM; OpenAI and Tavily go out directly; no Serverless VPC connector (a VM billed all the time) |
| `DB_SSLMODE=require` | the password and the data are encrypted on the way to the VM; the VM refuses connections without TLS (`hostssl`). `require` does not check the server's certificate (self-signed): see [Going further](05_production.md#from-lab-to-production) |
| Secrets pinned to a version | an instance reads them at start-up; `gcloud run services describe` shows only the secret name and version, never the value |
| `FORWARDED_ALLOW_IPS=*` | Cloud Run ends HTTPS in front of the container; without it the redirect `/ui` → `/ui/` points to `http://` |
| Min 0, max 2 | no charge when idle; caps cost and load on the e2-micro |

Later changes: each tab of the service page is edited in place, then **Redeploy** creates a new revision. The
editor shows the **latest** revision, which is not always the one serving traffic.
</details>

<details>
<summary><b>gcloud equivalent of Part 6</b></summary>

```bash
gcloud run deploy agent-api --image=$IMAGE_DIGEST --region=us-central1 \
 --service-account=$SA_EMAIL --cpu=1 --memory=512Mi --min=0 --max=2 \
 --set-env-vars=APP_ENV=prod,CHECKPOINTER=postgres,DB_HOST=$DB_HOST,DB_SSLMODE=require,FORWARDED_ALLOW_IPS='*' \
 --set-secrets=OPENAI_API_KEY=openai-api-key:1,TAVILY_API_KEY=tavily-api-key:1,POSTGRES_PASSWORD=db-password:1,JWT_SECRET=jwt-secret:1,INVITE_CODE=invite-code:1 \
 --network=default --subnet=default --vpc-egress=private-ranges-only \
 --startup-probe=httpGet.path=/ready,timeoutSeconds=3,periodSeconds=5,failureThreshold=12 \
 --liveness-probe=httpGet.path=/health \
 --allow-unauthenticated
```
</details>

---

## ✅ Check

Open `<URL>/ui` → **Create account** with the invite code → sign in → ask a question.

| Sign-up needs the invite code | A run, then an old session reopened |
|---|---|
| ![signup](images/C02_signup.png) | ![app](images/C03_reopened.png) |

- Each session has an id (click it to copy) and stays in the sidebar; a refresh reopens the same session.
- The header shows the revision that answered; bottom left, today's quota (`2 / 10 runs today`).

From a terminal:
```bash
URL=$(gcloud run services describe agent-api --format='value(status.url)')
curl -s $URL/ready
curl -s $URL/auth/config
TOKEN=$(curl -s -X POST $URL/auth/token -d "username=<you>&password=<your password>" \
  | uv run python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
curl -s $URL/v1/me -H "Authorization: Bearer $TOKEN"
```
```json
{"status":"ready","checks":{"agent":"ok","sessions":"ok","accepting":"ok","database":"ok"}}
{"signup_open":true,"invite_code_required":true}
{"user_id":"thiem","name":"Thiêm","runs_today":0,"runs_per_day":10}
```

- `"database":"ok"`: Cloud Run reaches Postgres on the VM through the VPC network, over TLS.
- Without the invite code, `POST /auth/signup` answers **403** *Sign-up needs a valid invite code*.
- No key in the service config (the cloud version of Session 03's `docker inspect`):
  `gcloud run services describe agent-api --format=export | grep -cE 'sk-|tvly-'` prints `0`.
- **Sign out** in the UI ends the sign-in on the server too: the old token now gets **401**.

---

**Next →** [Part 7–8 · Logs, rollback, limits, cost and cleanup](04_operate_and_cleanup.md)
