# Challenge 2 — fast, small, non-root (≈ 12 min)

**You learn:** how the build cache works, why the order of the lines decides the rebuild time, and how a multi-stage
build gives a small image that does not run as root.

## Read the file first

Copy the production files from the answer key, then open `Dockerfile`:
```bash
cp $LAB/Dockerfile $LAB/.dockerignore .
```

| Lines | Block | What to notice |
|---|---|---|
| 5 | uv image | uv comes from a pinned image (`uv:0.13.6`), not `pip install uv` |
| 7–14 | **1) dependencies** | only `pyproject.toml` and `uv.lock` are copied, then `uv sync --no-install-project` installs the packages |
| 16–18 | **2) code** | `COPY . .` comes **after** the packages, so a code edit does not reinstall them |
| 21–26 | **3) runtime** | a new, clean `python:3.12-slim` receives only `/app` (code + `.venv`); uv and its cache stay behind; `USER app` |
| 7, 21 | pinning | the base image is pinned by digest (`@sha256:…`): the same bytes on every build |

Open `.dockerignore` too: `.env`, virtual environments, `.git` and `tests/` never enter the image.

![Dependencies before code](images/cache_order.png)

## Do it

1. Build it and check the user:
   ```bash
   docker build -t agent-api:0.3.0 .
   docker run --rm agent-api:0.3.0 whoami
   docker image ls agent-api
   ```
2. Add one comment line at the end of `src/research_assistant/agent/agent.py`, then time a rebuild of each:
   ```bash
   time docker build --progress=plain -t agent-api:0.3.0 .
   time docker build -f Dockerfile.naive -t agent-api:naive .
   ```
   Remove the comment line afterwards.

## Check

`whoami` prints `app`. In the rebuild log of `Dockerfile` the dependency steps say `CACHED`:
```text
#10 [build 4/7] COPY pyproject.toml uv.lock ./
#10 CACHED
real    0m8.732s
```

| | `Dockerfile.naive` | `Dockerfile` |
|---|---|---|
| Rebuild after a one-line code change | 20–180 s (downloads every package again) | 8.5–8.8 s |
| Image size (disk / compressed) | 1.9 GB / 493 MB | 439 MB / 94 MB |
| User | root | app |

## Why

- Each instruction makes a **layer**. Docker reuses a layer if the instruction and its input files did not change; the
  first changed layer and **everything after it** is rebuilt. So: what changes rarely (packages) first, what changes
  often (code) last.
- **Multi-stage**: the tools needed to build (uv, cache) stay in the `build` stage; the final image has only what runs.
- **Non-root**: if someone exploits the app, they get user `app`, not `root`.
- **Pinned**: uv by version, base by digest, packages by `uv.lock` (`--locked` fails if the lock is out of date).

**Apple silicon (M1–M4).** Session 04 needs `linux/amd64` images. Try it now:
```bash
docker build --platform linux/amd64 -t agent-api:0.3.0-amd64 .
docker image inspect agent-api:0.3.0-amd64 --format '{{.Os}}/{{.Architecture}}'    # linux/amd64
```

**Next:** [Challenge 3 — keys at run time](03_keys_at_runtime.md)
