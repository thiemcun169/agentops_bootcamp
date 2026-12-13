"""Send the questions of examples/traffic.txt to the running service, one session per question, as a test user.

Each run becomes a trace in Langfuse, in the environment of the server (compose.yaml: production).
    uv run python examples/send_traffic.py [--api http://localhost:8000]
"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

from research_assistant.core.config import get_settings

parser = argparse.ArgumentParser()
parser.add_argument("--api", default="http://localhost:8000")
args = parser.parse_args()
questions = Path(__file__).with_name("traffic.txt").read_text(encoding="utf-8").splitlines()

# A test account (created on first use; the Session 04 sign-up, with INVITE_CODE if the service needs one).
USER = {"username": "traffic_bot", "password": "traffic-bot-password", "name": "Traffic bot"}
with httpx.Client(base_url=args.api, timeout=30) as c:
    invite = get_settings().invite_code.get_secret_value() or None  # INVITE_CODE of .env, if the service needs one
    c.post("/auth/signup", json={**USER, "invite_code": invite})  # 409 if it exists
    token = c.post("/auth/token", data={"username": USER["username"], "password": USER["password"]})
    token.raise_for_status()
HEADERS = {"Authorization": f"Bearer {token.json()['access_token']}"}


def ask(question: str) -> str:
    with httpx.Client(base_url=args.api, headers=HEADERS, timeout=180) as client:
        session_id = client.post("/v1/sessions").json()["session_id"]
        meta, done = {}, {}
        with client.stream("POST", f"/v1/sessions/{session_id}/runs", json={"message": question}) as r:
            if r.status_code != 200:  # 429: the daily quota of the test user (RUNS_PER_USER_PER_DAY) is used up
                r.read()
                return f"refused {r.status_code} {r.text[:80]} | {question[:58]}"
            event = None
            for line in r.iter_lines():
                if line.startswith("event: "):
                    event = line[7:]
                elif line.startswith("data: ") and event in ("metadata", "done", "error"):
                    (meta if event == "metadata" else done).update(json.loads(line[6:]))
    result = f"{done['seconds']:5.1f} s tools={len(done['tools'])}" if "seconds" in done else done.get("title")
    return f"trace {meta['trace_id'][:8]} {meta['prompt']} | {result} | {question[:58]}"


with ThreadPoolExecutor(max_workers=3) as pool:
    for line in pool.map(ask, questions):
        print(line)
