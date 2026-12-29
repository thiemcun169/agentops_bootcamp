"""Middleware around every tool call: one log line and one metric point, also when the tool fails.

A failed tool does not fail the run: its error goes back to the model as text and the HTTP status stays 200.
Without this file nothing outside the trace would show it.
https://docs.langchain.com/oss/python/langchain/middleware
"""
import logging
import time

from langchain.agents.middleware import AgentMiddleware

from research_assistant.core.metrics import tool_duration

logger = logging.getLogger(__name__)


def record(name: str, started: float, error_type: str | None) -> None:
    seconds = time.perf_counter() - started
    attributes = {"gen_ai.tool.name": name} | ({"error.type": error_type} if error_type else {})
    tool_duration.record(seconds, attributes)
    fields = {"event": "tool.failed" if error_type else "tool.completed", "tool": name, "seconds": round(seconds, 2)}
    if error_type:
        logger.warning("tool %s failed after %.2f s", name, seconds, extra=fields | {"error_type": error_type})
    else:
        logger.info("tool %s completed in %.2f s", name, seconds, extra=fields)


class ToolTelemetry(AgentMiddleware):
    async def awrap_tool_call(self, request, handler):  # the API runs the agent with astream()
        started, name = time.perf_counter(), request.tool_call["name"]
        try:
            result = await handler(request)
        except Exception as exc:
            record(name, started, type(exc).__name__)
            raise
        record(name, started, "tool_error" if getattr(result, "status", None) == "error" else None)
        return result

    def wrap_tool_call(self, request, handler):  # invoke(): the CLI and the tests
        started, name = time.perf_counter(), request.tool_call["name"]
        try:
            result = handler(request)
        except Exception as exc:
            record(name, started, type(exc).__name__)
            raise
        record(name, started, "tool_error" if getattr(result, "status", None) == "error" else None)
        return result
