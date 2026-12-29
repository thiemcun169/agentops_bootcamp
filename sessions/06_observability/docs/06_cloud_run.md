# Optional · The same signals on Cloud Run

> [← back to the README](../README.md)

The `lgtm` image is for development. On Cloud Run, use what the platform already has: Cloud Logging for the JSON lines,
Langfuse for the traces.

```bash
set -a && source deploy/cloudrun.env && set +a
printf %s "<sk-lf-…>" | gcloud secrets create langfuse-secret-key --data-file=-
gcloud secrets add-iam-policy-binding langfuse-secret-key \
  --member="serviceAccount:$SA_EMAIL" --role=roles/secretmanager.secretAccessor

gcloud run services update agent-api --region="$REGION" --no-cpu-throttling \
  --update-secrets=LANGFUSE_SECRET_KEY=langfuse-secret-key:latest \
  --update-env-vars="LOG_FORMAT=json,GCP_PROJECT=$PROJECT_ID,LANGFUSE_PUBLIC_KEY=<pk-lf-…>,LANGFUSE_BASE_URL=<your region>,LANGFUSE_TRACING_ENVIRONMENT=production"
```

- Do this **before** `deploy.yml` ships version 0.6.0: the new code needs the Langfuse keys at start-up. The workflow keeps
  the settings of the current revision.
- `GCP_PROJECT` adds `logging.googleapis.com/trace` to each line. **Logs Explorer** then groups the lines of a run with
  the request log: `jsonPayload.event="run.failed"` or `trace="projects/<project>/traces/<trace_id>"`.
- `--no-cpu-throttling` (instance-based billing) keeps the CPU on between requests. Traces are sent by a background
  thread; without CPU they can arrive late or be lost when the instance stops. It changes the bill: check the pricing.
- The nightly `live-smoke.yml` now also needs the secrets `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and the variable
  `LANGFUSE_BASE_URL`.
