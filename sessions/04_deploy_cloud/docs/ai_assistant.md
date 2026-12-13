# Let a coding agent help with the setup

Every part of this lab can be done in three ways: click in the **Console**, run **gcloud**, or ask a **coding agent**
(Claude Code, Codex, Gemini CLI, Cursor) to run gcloud for you. The agent is fastest, but you stay responsible for
what it creates and what it costs, so read every command before you approve it.

## 1. Install Google's official skills (once per repository)

Google publishes Agent Skills for its products in [github.com/google/skills](https://github.com/google/skills).
Three of them cover this lab:

| Skill | What it teaches the agent |
|---|---|
| `gcloud` | safe gcloud usage: validate flags, ask before destructive commands, keep output short |
| `cloud-run-basics` | Cloud Run services, revisions, deploy flags |
| `compute-vm-creation` | sizing, region, image, network and security defaults of a new VM |

Run this in **your** repository (it needs Node.js for `npx`):
```bash
npx skills add google/skills --skill gcloud --skill cloud-run-basics --skill compute-vm-creation -a claude-code -y
```
Output:
```
✓ cloud-run-basics (copied)    → ./.claude/skills/cloud-run-basics
✓ compute-vm-creation (copied) → ./.claude/skills/compute-vm-creation
✓ gcloud (copied)              → ./.claude/skills/gcloud
```
Other agents (Codex, Gemini CLI, Cursor…): run `npx skills add google/skills` without `-a` and pick your agent and
the skills from the menu. Review the skill files before use: they run with your
permissions.

The agent also needs gcloud signed in on your machine (`gcloud auth login`, Part 2). It never needs your API keys
in the chat: the prompts below read them from `.env`.

## 2. Prompts, one per part

Copy a prompt, replace `<PROJECT_ID>`, and approve each command after you read it. Each prompt states the cost
limits, so the agent does not pick a paid option.

**Part 2: APIs and gcloud**
```text
Use the gcloud skill. Project <PROJECT_ID>, region us-central1. Set them as gcloud defaults, then enable
run, artifactregistry, secretmanager and compute APIs. Show me the enabled list filtered to these four.
```

**Part 3: Postgres VM**
```text
Use the compute-vm-creation and gcloud skills. In <PROJECT_ID>, zone us-central1-a, create VM agent-pg-vm:
e2-micro, Debian 13, 30 GB *standard* persistent disk (free tier; not balanced), network tag postgres,
startup script from deploy/postgres-vm-startup.sh, no service account, no snapshot schedule, no Ops Agent.
Do not reserve a static IP.
Firewall on network default: create allow-postgres-from-subnet (tcp:5432 from 10.128.0.0/20) and allow-ssh-from-iap
(tcp:22 from 35.235.240.0/20), both for target tag postgres; then delete default-allow-ssh, default-allow-rdp,
default-allow-icmp and default-allow-internal after I confirm.
When the startup script has finished (serial port output shows "Finished google-startup-scripts"), remove the VM's
external IP. Then connect with gcloud compute ssh --tunnel-through-iap and create database "agent" owned by user
"agent" with the password stored in Secret Manager secret db-password.
Print the VM's internal IP and the firewall rules at the end.
```

**Part 4: image**
```text
Use the gcloud skill. Create Docker repository "agentops" in Artifact Registry (us-central1) if missing,
configure Docker auth, tag agent-api:0.4.0 as us-central1-docker.pkg.dev/<PROJECT_ID>/agentops/agent-api:0.4.0,
push it, and print the fully qualified digest from Artifact Registry
(gcloud artifacts docker images describe … image_summary.fully_qualified_digest).
```

**Part 5: secrets and identity**
```text
Use the gcloud skill. Read OPENAI_API_KEY and TAVILY_API_KEY from .env without printing them.
Create secrets openai-api-key, tavily-api-key, jwt-secret (random 32 bytes hex) and invite-code
("cole-" + 4 random hex bytes); db-password exists from Part 3. Create service account agent-api-runtime and grant it
roles/secretmanager.secretAccessor on each of the five secrets only (not on the project). Print the invite code.
```

**Part 6: deploy**
```text
Use the cloud-run-basics and gcloud skills. Deploy Cloud Run service agent-api in us-central1 from the image
digest of Part 4, service account agent-api-runtime, max instances 2, min instances 0, 1 vCPU, 512 MiB,
request-based billing. Env: APP_ENV=prod, CHECKPOINTER=postgres, DB_HOST=<VM internal IP>, DB_SSLMODE=require, FORWARDED_ALLOW_IPS=*.
Secrets as env vars (version 1): OPENAI_API_KEY, TAVILY_API_KEY, POSTGRES_PASSWORD, JWT_SECRET, INVITE_CODE. Direct VPC egress on network default, subnet default,
private ranges only. Startup probe GET /ready (timeout 3 s), liveness probe GET /health.
Allow unauthenticated invocations. Then curl /health and /ready.
```

**Part 7: rollback**
```text
Use the gcloud skill. List the revisions of agent-api and send 100% of traffic to <REVISION>. Do not deploy.
```

**Part 8: cleanup**
```text
Use the gcloud skill. In <PROJECT_ID>, list everything this lab created (Cloud Run service agent-api, VM
agent-pg-vm and its disk, Artifact Registry repo agentops, the five secrets, service account agent-api-runtime)
and the firewall rules allow-postgres-from-subnet and allow-ssh-from-iap, and delete them after I confirm. Keep the project and its budget.
```

## 3. What to check after the agent

- The **Console** shows the same resource the agent says it created (name, region, machine type, disk type).
- Billing → Reports the next day: the lab should stay at or near $0.
- No key appears in the chat, in a command line, or in `git diff`.
