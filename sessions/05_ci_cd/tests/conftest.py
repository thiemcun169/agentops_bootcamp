"""Offline API tests: no API key, no network, no model call.

Placeholder keys let Settings load (a real environment variable wins over .env, so the real keys are never used);
the real agent is replaced by FakeAgent through app.dependency_overrides.
"""
import os

os.environ.update(OPENAI_API_KEY="test-key", TAVILY_API_KEY="test-key", CORS_ORIGINS="[]", INVITE_CODE="",
                  MAX_USERS="3", RUNS_PER_USER_PER_DAY="2", RUNS_PER_DAY="3")  # small limits: the tests reach them

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage, ToolMessage  # noqa: E402

from research_assistant.api.deps import get_agent  # noqa: E402
from research_assistant.api.main import app  # noqa: E402
from research_assistant.core.config import get_settings  # noqa: E402

SETTINGS = get_settings()  # the instance the app uses (a test below re-imports the package, which makes a new one)



def sign_up(client, username: str, password: str = "correct horse") -> dict:
    """Create an account, sign in, return the Authorization header."""
    client.post("/auth/signup", json={"username": username, "password": password, "name": username.title()})
    token = client.post("/auth/token", data={"username": username, "password": password}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


class FakeAgent:
    """Replays the stream shape of the real agent: model asks for a tool, the tool answers, the model answers."""

    def __init__(self):
        self.history: dict[str, list] = {}

    async def astream(self, payload, config, stream_mode):
        call = {"id": "call_1", "name": "calculate", "args": {"expression": "12000 / 2.5"}}
        yield "updates", {"model": {"messages": [AIMessage("", tool_calls=[call],
                                                           usage_metadata={"input_tokens": 500, "output_tokens": 20,
                                                                           "total_tokens": 520})]}}
        yield "updates", {"tools": {"messages": [ToolMessage("4800.0", tool_call_id="call_1", name="calculate")]}}
        for text in ("It needs ", "4,800 kWh."):
            yield "messages", (AIMessageChunk(text), {"langgraph_node": "model"})
        answer = AIMessage("It needs 4,800 kWh.", usage_metadata={"input_tokens": 600, "output_tokens": 10,
                                                                   "total_tokens": 610})
        yield "updates", {"model": {"messages": [answer]}}
        thread = config["configurable"]["thread_id"]
        self.history.setdefault(thread, []).extend([HumanMessage(payload["messages"][0]["content"]), answer])

    async def aget_state(self, config):
        class State:
            values = {"messages": self.history.get(config["configurable"]["thread_id"], [])}
        return State()


@pytest.fixture
def client():
    with TestClient(app) as c:  # `with` runs the lifespan: fresh in-memory accounts, sessions and quotas per test
        fake = FakeAgent()
        app.dependency_overrides[get_agent] = lambda: fake  # every route now gets the fake, never the real model
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def alice(client) -> dict:
    return sign_up(client, "alice")


@pytest.fixture
def bob(client) -> dict:
    return sign_up(client, "bob")
