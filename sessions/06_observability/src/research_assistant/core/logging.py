"""Application logs on stdout, one event per line, every line tagged with the request, the run and the trace.

LOG_FORMAT=json (Compose, Cloud Run): one JSON object per line, with the field names Cloud Logging understands
(severity, message, time, logging.googleapis.com/trace). LOG_FORMAT=text: the readable lines of Session 02.

The middleware and the routers set the context variables; a logging filter copies them onto each record, so code
deep in the agent logs `request_id` without receiving it as an argument. `trace_id` comes from the active
OpenTelemetry span: it is the same id in the log, in Grafana (Tempo) and in Langfuse.
https://docs.cloud.google.com/logging/docs/structured-logging
"""
import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime

from opentelemetry import trace

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")
user_id_var: ContextVar[str] = ContextVar("user_id", default="-")
session_id_var: ContextVar[str] = ContextVar("session_id", default="-")
run_id_var: ContextVar[str] = ContextVar("run_id", default="-")

CONTEXT = {"request_id": request_id_var, "user_id": user_id_var, "session_id": session_id_var, "run_id": run_id_var}
TEXT_FORMAT = ("%(asctime)s %(levelname)s %(name)s request_id=%(request_id)s run_id=%(run_id)s "
               "trace_id=%(trace)s | %(message)s")
STANDARD = set(vars(logging.makeLogRecord({}))) | {"message", "asctime", "taskName"}  # attributes of every record


def current_trace_id() -> str:
    span = trace.get_current_span().get_span_context()
    return trace.format_trace_id(span.trace_id) if span.is_valid else "-"


class ContextFilter(logging.Filter):
    """Copy the context variables onto the record, and the active trace id for the lines on stdout."""

    def __init__(self, with_trace: bool = True):
        super().__init__()
        self.with_trace = with_trace  # the OpenTelemetry handler reads the trace id by itself

    def filter(self, record: logging.LogRecord) -> bool:
        for name, var in CONTEXT.items():
            setattr(record, name, var.get())
        if not self.with_trace:
            return True
        span = trace.get_current_span().get_span_context()
        record.trace = current_trace_id()
        record.span = trace.format_span_id(span.span_id) if span.is_valid else "-"
        return True


class JsonFormatter(logging.Formatter):
    """One JSON object per line. Values passed with `extra={...}` become fields you can filter on."""

    def __init__(self, gcp_project: str = ""):
        super().__init__()
        self.gcp_project = gcp_project

    def format(self, record: logging.LogRecord) -> str:
        entry = {"time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
                 "severity": record.levelname, "message": record.getMessage(), "logger": record.name}
        entry |= {k: getattr(record, k) for k in CONTEXT if getattr(record, k, "-") != "-"}
        if getattr(record, "trace", "-") != "-":
            entry |= {"trace_id": record.trace, "span_id": record.span}
            if self.gcp_project:  # Cloud Logging groups these lines under the request log of the same trace
                entry["logging.googleapis.com/trace"] = f"projects/{self.gcp_project}/traces/{record.trace}"
        entry |= {k: v for k, v in vars(record).items() if k not in STANDARD | set(CONTEXT) | {"trace", "span"}}
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False, default=str)


def setup_logging(level: str = "INFO", log_format: str = "text", gcp_project: str = "",
                  otel_handler: logging.Handler | None = None) -> None:
    """stdout for the platform (Docker, Cloud Run); `otel_handler` also sends each record to Loki (telemetry.py)."""
    stdout = logging.StreamHandler(sys.stdout)
    stdout.setFormatter(JsonFormatter(gcp_project) if log_format == "json"
                        else logging.Formatter(TEXT_FORMAT, datefmt="%H:%M:%S"))
    stdout.addFilter(ContextFilter())
    root = logging.getLogger()
    root.handlers[:] = [stdout]
    if otel_handler:
        otel_handler.addFilter(ContextFilter(with_trace=False))
        root.handlers.insert(0, otel_handler)  # first: the fields added for stdout are not sent twice
    root.setLevel(level)
    for noisy in ("httpx", "httpx2", "httpcore", "openai"):  # one line per HTTP call to the provider: too much at INFO
        logging.getLogger(noisy).setLevel(logging.WARNING)
