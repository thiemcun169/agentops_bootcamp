"""The three signals, offline: what a run writes to the log, to the trace and to the metrics, and that they agree."""
import json
import logging

import pytest
from conftest import SETTINGS
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from opentelemetry import trace
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from research_assistant.agent import tool_telemetry, tools
from research_assistant.agent.agent import RunContext, build_agent
from research_assistant.api.deps import get_agent
from research_assistant.api.main import app
from research_assistant.core import metrics
from research_assistant.core.config import PROJECT_DIR
from research_assistant.core.logging import ContextFilter, JsonFormatter

SPANS = InMemorySpanExporter()
trace.get_tracer_provider().add_span_processor(SimpleSpanProcessor(SPANS))  # the provider of setup_telemetry


class Lines(logging.Handler):
    """Collects each log line as the JSON the service would print."""

    def __init__(self):
        super().__init__()
        self.lines = []
        self.addFilter(ContextFilter())
        self.setFormatter(JsonFormatter(gcp_project="my-project"))

    def emit(self, record):
        self.lines.append(json.loads(self.format(record)))


@pytest.fixture
def lines(client):
    handler = Lines()
    logging.getLogger().addHandler(handler)
    yield handler.lines
    logging.getLogger().removeHandler(handler)


@pytest.fixture
def points(monkeypatch):
    """Every metric point recorded in the test: (instrument, value, attributes)."""
    out = []

    def spy(name):
        return lambda value, attributes=None: out.append((name, value, attributes or {}))

    monkeypatch.setattr(tool_telemetry.tool_duration, "record", spy("tool_duration"))
    monkeypatch.setattr(metrics.run_duration, "record", spy("run_duration"))
    return out


def start_run(client, headers, message="A question", **extra):
    sid = client.post("/v1/sessions", headers=headers).json()["session_id"]
    return client.post(f"/v1/sessions/{sid}/runs", headers=headers | extra, json={"message": message})


def metadata(response) -> dict:
    return json.loads(next(x[6:] for x in response.text.splitlines() if x.startswith("data: ")))


def test_every_line_of_a_run_carries_the_same_ids(client, alice, lines):
    response = start_run(client, alice, **{"X-Request-ID": "complaint-42"})
    run = [x for x in lines if x.get("run_id")]
    assert {x["request_id"] for x in run} == {"complaint-42"}  # the id the user can quote
    assert {x["trace_id"] for x in run} == {metadata(response)["trace_id"]}  # the id Langfuse and Grafana use
    assert run[0]["logging.googleapis.com/trace"] == f"projects/my-project/traces/{run[0]['trace_id']}"


def test_a_run_ends_with_exactly_one_closing_line(client, alice, lines):
    start_run(client, alice)
    events = [x["event"] for x in lines if str(x.get("event", "")).startswith("run.")]
    assert events == ["run.started", "run.completed"]
    done = next(x for x in lines if x.get("event") == "run.completed")
    assert done["severity"] == "INFO" and done["prompt"] == "research-assistant v1"
    assert (done["model_calls"], done["input_tokens"], done["output_tokens"]) == (2, 1100, 30)
    assert done["cost_usd"] == pytest.approx(0.00013, abs=1e-5)  # 1100 x 0.10 + 30 x 0.50 USD per million


def test_the_question_is_not_written_to_the_log(client, alice, lines):
    start_run(client, alice, message="my salary is a secret")
    assert "salary" not in json.dumps(lines)


def test_a_run_that_breaks_is_an_error_in_the_log_and_the_metric(client, alice, lines, points):
    class BrokenAgent:
        async def astream(self, *args, **kwargs):
            raise TimeoutError
            yield

    app.dependency_overrides[get_agent] = BrokenAgent
    response = start_run(client, alice)
    assert response.status_code == 200 and "event: error" in response.text  # the HTTP status cannot tell
    failed = next(x for x in lines if x.get("event") == "run.failed")
    assert (failed["severity"], failed["error_type"], failed["status"]) == ("ERROR", "TimeoutError", 504)
    assert [a["error.type"] for n, _, a in points if n == "run_duration"] == ["TimeoutError"]


def test_a_failed_tool_is_visible_although_the_run_completes(monkeypatch, lines, points):
    class Script(GenericFakeChatModel):
        def bind_tools(self, tools, **kwargs):
            return self

    def no_client(api_key):
        raise PermissionError("invalid API key")

    monkeypatch.setattr(tools, "TavilyClient", no_client)
    call = AIMessage("", tool_calls=[{"name": "web_search", "args": {"query": "heat pump"}, "id": "c1"}])
    agent = build_agent(SETTINGS, model=Script(messages=iter([call, AIMessage("Search is unavailable.")])))
    agent.invoke({"messages": [{"role": "user", "content": "q"}]}, context=RunContext("p"))
    failed = next(x for x in lines if x.get("event") == "tool.failed")
    assert (failed["tool"], failed["severity"]) == ("web_search", "WARNING")
    assert points[0][2] == {"gen_ai.tool.name": "web_search", "error.type": "tool_error"}


def test_a_request_the_platform_did_not_sample_is_still_traced(client, alice):
    SPANS.clear()
    trace_id = "4bf92f3577b34da6a3ce929d0e0e4736"
    start_run(client, alice, traceparent=f"00-{trace_id}-00f067aa0ba902b7-00")  # last field 00: not sampled
    names = [s.name for s in SPANS.get_finished_spans() if trace.format_trace_id(s.context.trace_id) == trace_id]
    assert "POST /v1/sessions/{session_id}/runs" in names  # same trace_id as the platform's request log


def test_metric_attributes_stay_low_cardinality(client, alice, points):
    start_run(client, alice)
    keys = {k for _, _, attributes in points for k in attributes}
    assert not keys & {"user_id", "session_id", "run_id", "trace_id", "request_id"}


def test_the_dashboard_only_uses_metrics_the_service_records():
    text = (PROJECT_DIR / "observability" / "dashboard.json").read_text(encoding="utf-8")
    for name in ("gen_ai_invoke_agent_duration_seconds", "gen_ai_execute_tool_duration_seconds",
                 "agent_run_time_to_first_token_seconds", "gen_ai_invoke_agent_inference_calls",
                 "gen_ai_client_inference_usage_input_tokens_total", "agent_run_cost_total"):
        assert name in text
