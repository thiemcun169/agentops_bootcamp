# Challenge 3 — keys at run time (≈ 8 min)

**You learn:** the image holds no key; keys arrive as environment variables when the container starts. A key built
into an image can be read by anyone who can pull it.

## Do it

1. Run the image; the keys come from `.env` at start-up:
   ```bash
   docker run -d --name agent-api --env-file .env -e APP_ENV=prod -p 8000:8000 agent-api:0.3.0
   curl -s $API/v1/info -H "$ALICE"
   ```
   Open http://localhost:8000/ui/, sign in with `alice-dev-token` and ask a question.
2. Check that the image itself holds no key (`docker history` shows every build step):
   ```bash
   docker history --no-trunc agent-api:0.3.0 | grep -c API_KEY
   ```
3. See where the key lives now: in this container's config, not in the image.
   ```bash
   docker inspect agent-api --format '{{json .Config.Env}}' | grep -o 'OPENAI_API_KEY=sk-[a-z]*'
   ```
4. Never do this: a key built into the image. Use a **fake** key (never a real one); the Dockerfile is typed in the
   terminal, no file needed:
   ```bash
   docker build -t leak-demo --build-arg OPENAI_API_KEY=sk-FAKE-for-the-leak-demo-000 - <<'EOF'
   FROM python:3.12-slim
   ARG OPENAI_API_KEY
   ENV OPENAI_API_KEY=$OPENAI_API_KEY
   EOF
   docker image inspect leak-demo --format '{{json .Config.Env}}'
   docker rmi leak-demo
   ```

## Check

```text
{"service":"research-assistant","version":"0.3.0","app_env":"prod","model":"openai:gpt-6-luna","prompt_sha256":"439f527b5660"}
0
OPENAI_API_KEY=sk-proj
WARN: SecretsUsedInArgOrEnv: Do not use ARG or ENV instructions for sensitive data (ARG "OPENAI_API_KEY") (line 2)
WARN: SecretsUsedInArgOrEnv: Do not use ARG or ENV instructions for sensitive data (ENV "OPENAI_API_KEY") (line 3)
["PATH=…","LANG=C.UTF-8",…,"OPENAI_API_KEY=sk-FAKE-for-the-leak-demo-000"]
```

## Why

- **One image, keys from the environment.** On your laptop they come from `.env` (gitignored). In production a secret
  manager gives them to the container when it starts (Session 04), so there is no `.env` file on the server.
- **Image vs container.** `ENV`, `ARG` and every layer are stored in the image: anyone who pulls it reads them, so a
  key that was ever in an image must be **revoked**. A run-time variable lives only in that container's config
  (step 3): only people who can run `docker` on that machine see it.
- `.dockerignore` lists `.env`, so `COPY . .` never copies your keys.
- The app holds keys as `SecretStr` (printed as `**********`): never log the raw environment.

Keep the `agent-api` container running for Challenge 4.

**Next:** [Challenge 4 — health check and graceful stop](04_health_and_stop.md)
