# Challenge 3 · GitHub → Google Cloud without a key

> ⏱ 10 min + 5 min live-code · [← back to the README](../README.md)

The old way: create a JSON key for a service account and store it as a GitHub secret. That key never expires; whoever
copies it can deploy until someone deletes it.

**Workload Identity Federation**: each job asks GitHub for a short OIDC token that says *which repository, branch and
workflow* is running. Google Cloud checks that token against a rule you wrote once, then hands the job an access token
that lasts about an hour. Nothing to store, nothing to rotate.

| Name | What it is |
|---|---|
| Pool `github` | the place in your project that accepts outside identities |
| Provider `github-repo` | trusts tokens from `https://token.actions.githubusercontent.com` whose `repository` is yours |
| Service account `agent-api-deployer` | what the workflow becomes in Google Cloud: deploy Cloud Run, push images |
| `agent-api-runtime` (Session 04) | what the service runs as; unchanged |

---

## 3.1 Run the setup script once

```bash
set -a && source deploy/cloudrun.env && set +a     # PROJECT_ID, REGION, SA_EMAIL, GITHUB_REPO, DEPLOYER_SA
bash deploy/setup_wif.sh
```

[`deploy/setup_wif.sh`](../deploy/setup_wif.sh) follows the steps of the
[google-github-actions/auth README](https://github.com/google-github-actions/auth#preferred-direct-workload-identity-federation)
and is safe to re-run:

| Step | Command | Why |
|---|---|---|
| 1 | `gcloud services enable iamcredentials.googleapis.com sts.googleapis.com` | token exchange APIs |
| 2 | `workload-identity-pools create github`, `providers create-oidc github-repo --attribute-condition="assertion.repository == '<owner>/<repo>'"` | only workflows of **your** repository get in, not any repository on GitHub |
| 3 | `iam service-accounts create agent-api-deployer` | a separate identity for deploys |
| 4 | `roles/run.admin` on the project, `roles/artifactregistry.writer` on `agentops`, `roles/iam.serviceAccountUser` on `agent-api-runtime` | deploy a revision, push the image, start it as the runtime account |
| 5 | `roles/iam.workloadIdentityUser` on the deployer for `principalSet://…/attribute.repository/<owner>/<repo>` | lets that repository act as the deployer |

It ends by printing the four values for GitHub.


---

## 3.2 Repository variables

Your repository → **Settings** → **Secrets and variables** → **Actions** → tab **Variables** → **New repository
variable**, four times, with the values the script printed:

| Name | Example |
|---|---|
| `WIF_PROVIDER` | `projects/<project number>/locations/global/workloadIdentityPools/github/providers/github-repo` |
| `DEPLOY_SA` | `agent-api-deployer@<project>.iam.gserviceaccount.com` |
| `GCP_PROJECT` | `<project>` |
| `GCP_REGION` | `us-central1` |

These are **variables**, not secrets: none of them lets anyone in. The **Secrets** tab stays empty.

---

## 3.3 Check it: `whoami.yml`

Push [`.github/workflows/whoami.yml`](../.github/workflows/whoami.yml) to `main` (through a pull request), then
**Actions** → **whoami** → **Run workflow**. The last two steps print the deployer account and the URL of `agent-api`.

Then try the failure: remove `id-token: write` from `whoami.yml` on a branch and run it there (**Run workflow** →
pick the branch). The auth step fails before Google Cloud is even called: without that permission GitHub gives the
job no OIDC token.

---

**Next →** [Challenge 4 · Build and deploy a candidate](04_deploy_candidate.md)
