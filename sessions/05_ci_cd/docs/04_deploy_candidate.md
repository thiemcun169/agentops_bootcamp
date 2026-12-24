# Challenge 4 · Build and deploy a candidate

> ⏱ 12 min + 5 min live-code · [← back to the README](../README.md)

After a merge to `main`, [`deploy.yml`](../.github/workflows/deploy.yml) tests the commit, builds **one** image, and
creates a new Cloud Run revision that gets **no traffic**. Users keep the current revision while a smoke test checks
the new one on its own URL.

```
test (ci.yml) ──► build ──► staging ──► production (Challenge 5)
```

---

## 4.1 `build`: one image per commit

```bash
gcloud auth configure-docker "$REGION-docker.pkg.dev" --quiet
TAG="${GITHUB_SHA::7}"                                   # e.g. 1a2b3c4
docker build -t "$REPOSITORY:$TAG" .
docker push "$REPOSITORY:$TAG"
echo "image=$(docker inspect --format='{{index .RepoDigests 0}}' "$REPOSITORY:$TAG")" >> "$GITHUB_OUTPUT"
```

- The tag is the commit: Artifact Registry → `agentops` → `agent-api` lists one tag per merged commit, never `latest`.
- The job passes the **digest** (`…/agent-api@sha256:…`) to the next job, as in Session 04: the revision runs exactly
  the image that was built, even if someone pushes the same tag again.
- The runner is `linux/amd64`, the platform Cloud Run needs; no `--platform` flag here.

---

## 4.2 `staging`: a revision with 0 % of the traffic

```yaml
- uses: google-github-actions/deploy-cloudrun@2028e2d7d30a78c6910e0632e48dd561b064884d  # v3.0.1
  with:
    service: ${{ env.SERVICE }}
    region: ${{ env.REGION }}
    image: ${{ needs.build.outputs.image }}
    suffix: ${{ needs.build.outputs.tag }}-${{ github.run_attempt }}
    env_vars: GIT_SHA=${{ github.sha }}
    no_traffic: true
    tag: candidate
```

| Input | Effect |
|---|---|
| `image` | the only part of the service that changes; secrets, VPC egress, probes and the runtime service account are kept from the current revision (Session 04) |
| `suffix` | revision name `agent-api-<sha>-<attempt>`: Cloud Run → Revisions shows which commit each revision is |
| `env_vars: GIT_SHA=…` | merged with the service's variables; `/version` and `/v1/info` report it |
| `no_traffic: true` | the new revision starts and passes its startup probe (`/ready`), but users are not sent to it |
| `tag: candidate` | the revision gets its own URL `https://candidate---<service host>` |

---

## 4.3 Smoke test on the candidate URL

```bash
URL=$(gcloud run services describe "$SERVICE" --region="$REGION" --format='value(status.url)')
CANDIDATE="https://candidate---${URL#https://}"
curl -fsS --retry 5 --retry-all-errors "$CANDIDATE/ready"; echo
VERSION=$(curl -fsS "$CANDIDATE/version"); echo "$VERSION"
[[ "$VERSION" == *"$GITHUB_SHA"* ]] || { echo "::error::candidate does not run $GITHUB_SHA"; exit 1; }
```

`/version` is public and calls no model, so the check costs nothing and needs no account:
`{"version":"0.5.0","git_sha":"<the 40-character commit>"}`. `/ready` also checks the database (Session 04).

---

## 4.4 Your turn

1. Merge a small change (e.g. a word in `static/index.html`) to `main`.
2. **Actions** → **deploy**: `test` → `build` → `staging` turn green; `production` waits (Challenge 5).
3. Cloud Run → `agent-api` → **Revisions**: the new revision `agent-api-<sha>-1` has **0 %** and the tag `candidate`.
4. Open `https://candidate---<service host>/ui`: the header ends with the short commit. The main URL still shows the
   previous commit.

---

**Next →** [Challenge 5 · Production and rollback](05_production_rollback.md)
