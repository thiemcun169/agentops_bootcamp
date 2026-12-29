"""Runs: send one message to the agent and receive the run as Server-Sent Events (text/event-stream).

Session 06: every run leaves three signals that share one trace_id.
  trace    Langfuse observation `agent-run` (question, answer, model and tool calls), inside the HTTP request span
  logs     run.started, then exactly one of run.completed / run.failed / run.cancelled
  metrics  duration, time to first token, model calls, tokens, cost (core/metrics.py)
"""
import asyncio
import logging
import time
import uuid
from collections.abc import AsyncIterable

from fastapi import APIRouter, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from langfuse import get_client, propagate_attributes
from langfuse.langchain import CallbackHandler

from research_assistant.agent.agent import RunContext, load_prompt, prompt_label
from research_assistant.agent.events import short, stream_run
from research_assistant.api.deps import Agent, CurrentUser, OwnedSession, RunAllowed, Sessions, SettingsDep
from research_assistant.api.errors import problem, run_failure
from research_assistant.core.logging import current_trace_id, request_id_var, run_id_var
from research_assistant.core.metrics import first_token, record_run, record_usage
from research_assistant.schemas import RunRequest

router = APIRouter(prefix="/sessions", tags=["runs"])
logger = logging.getLogger(__name__)


@router.post("/{session_id}/runs", response_class=EventSourceResponse, dependencies=[RunAllowed])
async def create_run(body: RunRequest, session: OwnedSession, user_id: CurrentUser, agent: Agent,
                     sessions: Sessions, settings: SettingsDep, request: Request) -> AsyncIterable[ServerSentEvent]:
    """Run the agent on this session. Every check (token, owner, body, quota) passes before the first byte is sent."""
    run_id, seq, started = uuid.uuid4().hex[:8], 0, time.monotonic()
    run_id_var.set(run_id)  # every log line of this run now carries run_id

    def event(name: str, data: dict) -> ServerSentEvent:
        nonlocal seq
        seq += 1
        return ServerSentEvent(event=name, data=data, id=f"{run_id}-{seq}")

    if session.title == "New session":
        await sessions.rename(session, short(body.message, 60))
    prompt = load_prompt(settings)  # the version the label points to now (cached by the SDK, refreshed every 60 s)
    version, waiting = prompt_label(prompt), True

    # Root observation of the trace, and attributes copied to every child (model calls, tool calls).
    with get_client().start_as_current_observation(as_type="agent", name="agent-run",
                                                   input={"question": body.message}) as root, \
            propagate_attributes(user_id=user_id, session_id=session.session_id, trace_name="agent-run",
                                 version=request.app.state.info.version, prompt=prompt,
                                 metadata={"request_id": request_id_var.get(), "run_id": run_id}):

        def finish(level: int, outcome: str, error_type: str | None = None, **fields) -> None:
            """The end of a run, whatever happened: one log line and one metric point."""
            seconds = round(time.monotonic() - started, 1)
            record_run(seconds, version, error_type)
            logger.log(level, "run %s in %.1f s", outcome, seconds,
                       extra={"event": f"run.{outcome}", "prompt": version, "seconds": seconds, **fields}
                       | ({"error_type": error_type} if error_type else {}))

        # the message itself is not logged: it is in the trace, where access is controlled
        logger.info("run started", extra={"event": "run.started", "prompt": version, "message_chars": len(body.message)})
        yield event("metadata", {"run_id": run_id, "session_id": session.session_id, "trace_id": current_trace_id(),
                                 "prompt": version})
        stream = stream_run(agent, body.message, session.session_id, context=RunContext(prompt.prompt),
                            callbacks=[CallbackHandler()])
        try:
            while True:
                try:  # the deadline covers the whole run, not each event
                    name, data = await asyncio.wait_for(anext(stream),
                                                        settings.run_timeout_s - (time.monotonic() - started))
                except StopAsyncIteration:
                    break
                if await request.is_disconnected():  # the user closed the tab: stop paying for model and tool calls
                    finish(logging.WARNING, "cancelled", "client_disconnected")
                    root.update(level="WARNING", status_message="client disconnected")
                    return
                if name == "token" and waiting:
                    waiting = False
                    first_token.record(time.monotonic() - started)
                if name == "done":
                    usd = record_usage(data, settings.model, settings.price_input_per_mtok,
                                       settings.price_output_per_mtok)
                    finish(logging.INFO, "completed", model_calls=data["model_calls"], tools=data["tools"],
                           input_tokens=data["input_tokens"], output_tokens=data["output_tokens"],
                           cost_usd=round(usd, 5))
                    root.update(output={"answer": data["answer"], "tools": data["tools"]})
                yield event(name, data)
        except asyncio.CancelledError:
            finish(logging.WARNING, "cancelled", "cancelled")
            root.update(level="WARNING", status_message="cancelled")
            raise
        except Exception as exc:  # status 200 went out with the first byte: report the failure as an event
            status, detail = run_failure(exc)
            finish(logging.ERROR, "failed", type(exc).__name__, status=status)
            root.update(level="ERROR", status_message=f"{status} {detail}")
            yield event("error", problem(status, detail, request.url.path))
        finally:
            await stream.aclose()
