#!/usr/bin/env bash
# Session 05 · Let GitHub Actions deploy to Cloud Run without a service account key (Workload Identity Federation).
# Run once, after Session 04 (service agent-api, repository agentops, runtime account agent-api-runtime exist):
#   set -a && source deploy/cloudrun.env && set +a     # PROJECT_ID, REGION, SA_EMAIL, GITHUB_REPO, DEPLOYER_SA
#   bash deploy/setup_wif.sh
# Steps follow https://github.com/google-github-actions/auth#preferred-direct-workload-identity-federation
# and the roles in https://github.com/google-github-actions/deploy-cloudrun#authorization. Safe to re-run.
set -euo pipefail
: "${PROJECT_ID:?set PROJECT_ID}" "${REGION:?set REGION}" "${SA_EMAIL:?set SA_EMAIL}"
: "${GITHUB_REPO:?set GITHUB_REPO to owner/name of your repository}" "${DEPLOYER_SA:?set DEPLOYER_SA}"
POOL=github
PROVIDER=github-repo
gcloud config set project "$PROJECT_ID" >/dev/null

echo "1/5 APIs for token exchange"
gcloud services enable iamcredentials.googleapis.com sts.googleapis.com

echo "2/5 Workload Identity Pool '$POOL' and OIDC provider '$PROVIDER'"
gcloud iam workload-identity-pools describe "$POOL" --location=global >/dev/null 2>&1 ||
  gcloud iam workload-identity-pools create "$POOL" --location=global --display-name="GitHub Actions"
# The condition is checked on every token: only workflows of GITHUB_REPO get in, not every repository on GitHub.
gcloud iam workload-identity-pools providers describe "$PROVIDER" --location=global \
  --workload-identity-pool="$POOL" >/dev/null 2>&1 ||
  gcloud iam workload-identity-pools providers create-oidc "$PROVIDER" --location=global \
    --workload-identity-pool="$POOL" --display-name="GitHub repo" \
    --issuer-uri="https://token.actions.githubusercontent.com" \
    --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref" \
    --attribute-condition="assertion.repository == '${GITHUB_REPO}'"

echo "3/5 Service account $DEPLOYER_SA (deploys; the service itself still runs as $SA_EMAIL)"
gcloud iam service-accounts describe "$DEPLOYER_SA" >/dev/null 2>&1 ||
  gcloud iam service-accounts create "${DEPLOYER_SA%%@*}" --display-name="GitHub Actions deployer"

echo "4/5 Roles: deploy Cloud Run, push to agentops, act as the runtime account"
gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:$DEPLOYER_SA" \
  --role=roles/run.admin --condition=None >/dev/null
gcloud artifacts repositories add-iam-policy-binding agentops --location="$REGION" \
  --member="serviceAccount:$DEPLOYER_SA" --role=roles/artifactregistry.writer >/dev/null
gcloud iam service-accounts add-iam-policy-binding "$SA_EMAIL" \
  --member="serviceAccount:$DEPLOYER_SA" --role=roles/iam.serviceAccountUser >/dev/null

echo "5/5 Let workflows of $GITHUB_REPO act as $DEPLOYER_SA"
POOL_NAME=$(gcloud iam workload-identity-pools describe "$POOL" --location=global --format='value(name)')
gcloud iam service-accounts add-iam-policy-binding "$DEPLOYER_SA" --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/${POOL_NAME}/attribute.repository/${GITHUB_REPO}" >/dev/null

echo
echo "GitHub → your repository → Settings → Secrets and variables → Actions → Variables → New repository variable:"
echo "  WIF_PROVIDER = $(gcloud iam workload-identity-pools providers describe "$PROVIDER" --location=global \
  --workload-identity-pool="$POOL" --format='value(name)')"
echo "  DEPLOY_SA    = $DEPLOYER_SA"
echo "  GCP_PROJECT  = $PROJECT_ID"
echo "  GCP_REGION   = $REGION"
