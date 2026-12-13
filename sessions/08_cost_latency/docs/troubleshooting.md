# Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `tavily-search` shows no cost | the model definition was added after the run: prices apply to new observations only. Check Settings → Models: name `tavily-search`, pattern `(?i)^tavily-search$`, usage type `search_credits` |
| `tavily-search` is a span without cost | it was recorded with `as_type="tool"` or `"span"`: Langfuse keeps cost on `generation` (and `embedding`) only |
| `compare.py` prints `runs 0` | the run name is not a tag on the traces (run `experiment.py <name>` again) or Langfuse has not indexed it yet (wait a minute) |
| `claude mcp list`: langfuse ✘ / 401 | wrong region in `LANGFUSE_BASE_URL` (EU `cloud.langfuse.com`, US `us.cloud.langfuse.com`) or a public key instead of the secret key |
| Gateway log: `password authentication failed for user "agent"` | the Postgres volume was created with another `POSTGRES_PASSWORD`: put that password back in `.env` |
| Gateway: `No connected db.` or no `litellm` database | the volume existed before `gateway/initdb/`: [setup](00_setup.md) step 3 (`createdb`) |
| `required variable LITELLM_MASTER_KEY is missing` | [setup](00_setup.md) step 2 |
| `403 … not available for this API key` on a fallback | the virtual key does not list the backup model: add it to the key's Models |
| A run through the gateway takes over a minute | `429` from a too-tight RPM; raise the key's RPM or lower `max_concurrency` |
| `Recursion limit of 20 reached` in an experiment | the agent loops on that case (search again and again): look at its trace; do not raise the limit to hide it |
| `search failed: … usage limit` | Tavily credits of the month are used up (`curl https://api.tavily.com/usage …`) |
