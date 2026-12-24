# Challenge 5 · Production and rollback

> ⏱ 12 min + 5 min live-code · [← back to the README](../README.md)

The candidate passed its smoke test. A person decides when users get it; if something goes wrong, one workflow sends
the traffic back to the previous revision. Nothing is rebuilt either way.

---

## 5.1 The `production` environment

Your repository → **Settings** → **Environments** → **New environment** → `production` → **Configure environment**:

| Setting | Value |
|---|---|
| Required reviewers | ✔ → yourself (or your team) |
| Prevent self-review | off when you work alone; on in a team, so the person who merged is not the one who approves |
| Deployment branches and tags | **Selected branches and tags** → `main` |

**Save protection rules**. A job with `environment: production` now stops in **Waiting** until a reviewer approves,
and only branches you allowed can deploy there.

> [!NOTE]
> Required reviewers need a public repository, or a paid plan for a private one.

---

## 5.2 Approve the release

In [`deploy.yml`](../.github/workflows/deploy.yml):

```yaml
production:
  needs: staging
  environment:
    name: production
  steps:
    # auth + setup-gcloud as in build
    - run: |
        gcloud run services update-traffic "$SERVICE" --region="$REGION" --to-latest
        URL=$(gcloud run services describe "$SERVICE" --region="$REGION" --format='value(status.url)')
        curl -fsS "$URL/version"; echo
```

Open the waiting run → **Review deployments** → ✔ `production` → **Approve and deploy**. The job moves 100 % of the
traffic to the newest revision and prints `/version` from the main URL: the commit you just merged. The run summary
shows `Released <sha>`.

`concurrency: group: deploy-production, cancel-in-progress: false` (in `deploy.yml` and `rollback.yml`): a second
merge waits until this release is finished, and a rollback never runs during a deploy.

---

## 5.3 Roll back

A rollback drill: release a change you can see, then go back without rebuilding anything.

1. Change the page title in `static/index.html` (e.g. add `· v0.5.0`), merge, approve `production`. The UI shows the
   new title and the header ends with the new short commit.
2. Cloud Run → `agent-api` → **Revisions**: copy the name of the previous revision, e.g. `agent-api-1a2b3c4-1`.
3. **Actions** → **rollback** → **Run workflow** → revision `agent-api-1a2b3c4-1` → approve `production`.
4. The job prints `/version` with the previous commit; reload the UI: the old title is back.

[`rollback.yml`](../.github/workflows/rollback.yml) checks the input (`^agent-api-[a-z0-9-]+$`), reads it from `env`
(never pasted into the script), then:

```bash
gcloud run services update-traffic "$SERVICE" --region="$REGION" --to-revisions="$REVISION=100"
```

> [!WARNING]
> After a rollback the traffic is **pinned** to that revision. The next `deploy.yml` run creates its candidate with
> 0 % as usual, and its `production` job moves the traffic back with `--to-latest`.

A real fix is a new pull request: it goes through CI, candidate and approval like any change. Two things a rollback
does not undo: data already written (sessions, accounts in Postgres) and variables set with `env_vars`, which are
**merged** into every later revision (to remove one, deploy with `env_vars_update_strategy: overwrite` or in the
Console).

---

## 5.4 Tag the release

When production is healthy, mark the commit that runs there:

```bash
git switch main && git pull
git tag -a v0.5.0 -m "Session 05: CI/CD"
git push origin v0.5.0
gh release create v0.5.0 --generate-notes      # optional: a GitHub Release with the merged pull requests
```

`/version` gives the commit, the tag gives it a name, the revision name gives the image: from any one you find the
other two.

---

## Going further

- **Nightly live test**: add the repository **secrets** `OPENAI_API_KEY` and `TAVILY_API_KEY` (a key of an OpenAI
  project with a hard spend limit), then [`live-smoke.yml`](../.github/workflows/live-smoke.yml) runs
  `uv run pytest tests_live -m live -v` every night at 02:17 (UTC+7) and on **Run workflow**.
- **Canary**: before `--to-latest`, send 10 % with
  `gcloud run services update-traffic agent-api --region=$REGION --to-tags=candidate=10`, watch the logs of the new
  revision for a few minutes, then promote.
- **Lock the actions**: every `uses:` is pinned to a commit SHA, and `tests/test_workflows.py` fails if one is not. To
  update an action, copy the new release's commit from its Releases page and change the comment `# vX.Y.Z`.
