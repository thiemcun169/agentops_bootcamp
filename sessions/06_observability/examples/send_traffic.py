"""Send the questions of examples/traffic.txt to the running service, one session per question, as a test user.

    uv run python examples/send_traffic.py [--api http://localhost:8000] [--repeat 3]
Prints what a user could tell you about each run: the time, whether the answer has a source, and the request_id.
"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

from research_assistant.core.config import get_settings

parser = argparse.ArgumentParser()
parser.add_argument("--api", default="http://localhost:8000")
parser.add_argument("--repeat", type=int, default=1, help="send the list N times (the dashboard needs a few minutes of traffic)")
args = parser.parse_args()
questions = Path(__file__).with_name("traffic.txt").read_text(encoding="utf-8").splitlines() * args.repeat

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
                return f"HTTP {r.status_code} {r.text[:80]} | {question[:50]}"
            event = None
            for line in r.iter_lines():
                if line.startswith("event: "):
                    event = line[7:]
                elif line.startswith("data: ") and event in ("metadata", "done", "error"):
                    (meta if event == "metadata" else done).update(json.loads(line[6:]))
    if "seconds" not in done:
        result = f"error: {done.get('title')}"
    else:
        result = f"{done['seconds']:5.1f} s  {'source' if 'http' in done['answer'] else 'NO SOURCE'}"
    return f"HTTP 200  {result:18}  request_id={r.headers['x-request-id']}  {meta.get('prompt')}  {question[:50]}"


with ThreadPoolExecutor(max_workers=2) as pool:
    for line in pool.map(ask, questions):
        print(line, flush=True)
