# Challenge 1 — the first Dockerfile (≈ 10 min)

**You learn:** a Dockerfile is the recipe, an image is the result of the build (code + Python + installed packages +
start command, frozen), a container is that image running as a process.

## Do it

1. In your repository, create `Dockerfile.naive` (comments must sit on their own line in a Dockerfile):
   ```dockerfile
   # start from an image that already has Python
   FROM python:3.12
   # work in /app inside the image, copy the project there, install the packages
   WORKDIR /app
   COPY . .
   RUN pip install uv && uv sync
   # the port the server uses, and what a container runs when it starts
   EXPOSE 8000
   CMD ["uv", "run", "fastapi", "run"]
   ```
2. Build the image, then start a container from it:
   ```bash
   docker build -f Dockerfile.naive -t agent-api:naive .
   docker run -d --name naive --env-file .env -p 8000:8000 agent-api:naive
   ```
   `-p 8000:8000` connects port 8000 of your machine to port 8000 of the container.
3. Wait a few seconds for start-up, then call it and ask who runs the process inside:
   ```bash
   curl -s $API/health
   docker exec naive whoami
   docker image ls agent-api:naive
   docker rm -f naive
   ```
4. Run the **same image** with the development server and call it again:
   ```bash
   docker run -d --name devtest --env-file .env -p 8000:8000 agent-api:naive uv run fastapi dev
   curl -s $API/health
   docker rm -f devtest
   ```

## Check

```text
{"status":"ok"}
root
agent-api:naive   …   2.31GB
curl: (56) Recv failure: Connection reset by peer        <- step 4
```

## Why

- `fastapi dev` listens on `127.0.0.1`. Inside a container that address is the container itself, so traffic from your
  machine never reaches it. `fastapi run` listens on `0.0.0.0` (every interface): **a server in a container listens on
  `0.0.0.0`**.
- It works, but it is not production-ready: the image is 2.3 GB. `COPY . .` copied **everything**, including your
  `.venv` and your `.env` with the keys, because there is no `.dockerignore` yet: never push this image.
  It also runs as `root`, and every code change reinstalls all packages. Challenge 2 fixes all of it.

Compare with the answer key: `$LAB/Dockerfile.naive`.

**Next:** [Challenge 2 — fast, small, non-root](02_production_dockerfile.md)
