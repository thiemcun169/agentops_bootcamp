"""The API contract, offline: status codes, error body, isolation, the SSE stream, health checks."""
import json
import sys

from conftest import SETTINGS, sign_up
from fastapi.testclient import TestClient

from research_assistant.api.main import app


def new_session(client, headers) -> str:
    return client.post("/v1/sessions", headers=headers).json()["session_id"]


def sse_events(text: str) -> list[tuple[str, dict]]:
    """Parse a text/event-stream body into (event, data) pairs."""
    out = []
    for block in text.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        out.append((fields["event"], json.loads(fields["data"])))
    return out


def test_health_and_ready(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ready").json()["status"] == "ready"


def test_version_is_public_and_shows_the_commit(client, monkeypatch):
    assert client.get("/version").json() == {"version": "0.6.0", "git_sha": None}  # no token needed
    monkeypatch.setenv("GIT_SHA", "a1b2c3d4e5f6")
    with TestClient(app) as c:  # the lifespan reads GIT_SHA once at start-up, like a new Cloud Run revision
        assert c.get("/version").json()["git_sha"] == "a1b2c3d4e5f6"


def test_ready_is_503_while_draining(client):
    client.app.state.accepting = False  # what shutdown sets: still alive, but must not get new traffic
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 503


def test_info_comes_from_the_release(client, alice):
    info = client.get("/v1/info", headers=alice).json()
    assert info["version"] == "0.6.0" and info["model"].startswith("openai:")
    assert info["revision"] is None  # K_REVISION is set only on Cloud Run
    assert info["prompt"] == "research-assistant v1"
    assert info["git_sha"] is None  # GIT_SHA is set only by the deploy workflow


def test_missing_token_is_401_problem(client):
    r = client.get("/v1/info")
    assert r.status_code == 401
    assert r.headers["content-type"] == "application/problem+json"
    assert r.json()["request_id"] == r.headers["x-request-id"]  # the id in the body is the one in the logs


def test_empty_message_is_422(client, alice):
    r = client.post(f"/v1/sessions/{new_session(client, alice)}/runs", headers=alice, json={"message": ""})
    assert r.status_code == 422
    assert r.json()["errors"][0]["loc"] == ["body", "message"]


def test_user_id_in_body_is_rejected(client, alice):
    r = client.post(f"/v1/sessions/{new_session(client, alice)}/runs", headers=alice,
                    json={"message": "hi", "user_id": "bob"})
    assert r.status_code == 422  # extra="forbid": the user comes from the token only


def test_other_users_session_is_404(client, alice, bob):
    alice_session = new_session(client, alice)
    assert client.get(f"/v1/sessions/{alice_session}", headers=bob).status_code == 404
    r = client.post(f"/v1/sessions/{alice_session}/runs", headers=bob, json={"message": "hi"})
    assert r.status_code == 404  # refused before the stream starts: no agent call, no event
    assert client.get("/v1/sessions", headers=bob).json() == []
    assert client.get("/v1/me", headers=bob).json()["runs_today"] == 0  # a refused run is not counted


def test_run_streams_events_in_order(client, alice):
    session_id = new_session(client, alice)
    r = client.post(f"/v1/sessions/{session_id}/runs", headers=alice, json={"message": "kWh for 12,000 kWh heat?"})
    assert r.headers["content-type"].startswith("text/event-stream")
    events = sse_events(r.text)
    assert [e for e, _ in events] == ["metadata", "step", "tool_call", "step", "tool_result",
                                      "token", "token", "step", "done"]
    done = events[-1][1]
    assert done["answer"] == "It needs 4,800 kWh." and done["model_calls"] == 2 and done["input_tokens"] == 1100
    history = client.get(f"/v1/sessions/{session_id}", headers=alice).json()["messages"]
    assert [m["role"] for m in history] == ["user", "assistant"]


def test_session_id_must_be_a_uuid(client, alice):
    r = client.get("/v1/sessions/not-a-uuid", headers=alice)
    assert r.status_code == 422 and r.json()["errors"][0]["type"] == "uuid_parsing"


def test_request_id_is_kept_from_the_client(client):
    r = client.get("/health", headers={"X-Request-ID": "abc-123"})
    assert r.headers["x-request-id"] == "abc-123"
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"


def test_agent_layer_does_not_import_fastapi():
    for name in [m for m in sys.modules if m == "fastapi" or m.startswith(("fastapi.", "research_assistant"))]:
        del sys.modules[name]
    import research_assistant.agent.agent  # noqa: F401
    import research_assistant.agent.events  # noqa: F401
    assert "fastapi" not in sys.modules


# ── Accounts and quotas (Session 04) ──────────────────────────────────────────────

def test_wrong_password_and_bad_token_are_401(client, alice):
    r = client.post("/auth/token", data={"username": "alice", "password": "wrong password"})
    assert r.status_code == 401 and r.json()["detail"] == "Incorrect username or password"
    assert client.get("/v1/me", headers={"Authorization": "Bearer not.a.jwt"}).status_code == 401
    assert client.get("/v1/me", headers=alice).json() == {"user_id": "alice", "name": "Alice", "runs_today": 0,
                                                          "runs_per_day": 2}


def test_expired_token_is_401(client, alice):
    from datetime import datetime, timedelta, timezone

    import jwt
    old = jwt.encode({"sub": "alice", "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
                     SETTINGS.jwt_secret.get_secret_value(), algorithm="HS256")
    assert client.get("/v1/me", headers={"Authorization": f"Bearer {old}"}).status_code == 401


def test_signup_rules(client, alice):
    taken = {"username": "alice", "password": "another one", "name": "A"}
    assert client.post("/auth/signup", json=taken).status_code == 409
    bad_name = {"username": "Bad Name", "password": "long enough", "name": "B"}
    assert client.post("/auth/signup", json=bad_name).status_code == 422
    sign_up(client, "bob"), sign_up(client, "carol")  # MAX_USERS=3 reached
    r = client.post("/auth/signup", json={"username": "dave", "password": "long enough", "name": "Dave"})
    assert r.status_code == 403 and client.get("/auth/config").json()["signup_open"] is False


def test_invite_code(client):
    from pydantic import SecretStr

    settings = SETTINGS
    settings.invite_code = SecretStr("cole-2026")
    try:
        body = {"username": "erin", "password": "long enough", "name": "Erin"}
        assert client.post("/auth/signup", json=body).status_code == 403
        assert client.post("/auth/signup", json=body | {"invite_code": "cole-2026"}).status_code == 201
        assert client.get("/auth/config").json()["invite_code_required"] is True
    finally:
        settings.invite_code = SecretStr("")


def test_daily_quota_per_user_and_for_everyone(client, alice, bob):
    def run(headers):
        return client.post(f"/v1/sessions/{new_session(client, headers)}/runs", headers=headers, json={"message": "hi"})
    assert run(alice).status_code == 200 and run(alice).status_code == 200  # RUNS_PER_USER_PER_DAY=2
    r = run(alice)
    assert r.status_code == 429 and "2 runs per user" in r.json()["detail"] and int(r.headers["retry-after"]) > 0
    assert run(bob).status_code == 200  # RUNS_PER_DAY=3 reached with this one
    r = run(bob)
    assert r.status_code == 429 and "3 runs for all users" in r.json()["detail"]
    assert client.get("/v1/me", headers=bob).json()["runs_today"] == 1  # the refused run is not counted


def test_sessions_newest_first(client, alice):
    first, second = new_session(client, alice), new_session(client, alice)
    assert [s["session_id"] for s in client.get("/v1/sessions", headers=alice).json()] == [second, first]


def test_sign_out_revokes_the_token(client, alice):
    assert client.post("/auth/logout", headers=alice).status_code == 204
    assert client.get("/v1/me", headers=alice).status_code == 401  # the same, unexpired token is refused now
    again = sign_up(client, "alice")  # signing in again gives a token with the new version
    assert client.get("/v1/me", headers=again).status_code == 200


def test_repeated_wrong_passwords_lock_the_username(client, alice):
    wrong = {"username": "alice", "password": "wrong password"}
    for _ in range(SETTINGS.sign_in_max_failures):
        assert client.post("/auth/token", data=wrong).status_code == 401
    r = client.post("/auth/token", data={"username": "alice", "password": "correct horse"})
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0  # even the right password waits
    ghost = {"username": "nobody", "password": "x"}  # unknown names lock the same way: no hint that a name exists
    codes = [client.post("/auth/token", data=ghost).status_code for _ in range(SETTINGS.sign_in_max_failures + 1)]
    assert codes[-1] == 429
