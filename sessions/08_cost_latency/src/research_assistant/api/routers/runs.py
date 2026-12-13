"""Runs: send one message to the agent and receive the run as Server-Sent Events (text/event-stream).

Session 07: every run is one Langfuse trace. Its root observation `agent-run` holds the question and the final
answer: that is what the online evaluators read. Each model call is linked to the prompt version it used.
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
from research_assistant.schemas import RunRequest

router = APIRouter(prefix="/sessions", tags=["runs"])
logger = logging.getLogger(__name__)


@router.post("/{session_id}/runs", response_class=EventSourceResponse, dependencies=[RunAllowed])
async def create_run(body: RunRequest, session: OwnedSession, user_id: CurrentUser, agent: Agent,
                     sessions: Sessions, settings: SettingsDep, request: Request) -> AsyncIterable[ServerSentEvent]:
    """Run the agent on this session. Every check (token, owner, body, quota) passes before the first byte is sent."""
    run_id, seq, started = uuid.uuid4().hex[:8], 0, time.monotonic()

    def event(name: str, data: dict) -> ServerSentEvent:
        nonlocal seq
        seq += 1
        return ServerSentEvent(event=name, data=data, id=f"{run_id}-{seq}")

    if session.title == "New session":
        await sessions.rename(session, short(body.message, 60))
    prompt = load_prompt(settings)  # the version the label points to now (cached by the SDK, refreshed every 60 s)
    logger.info("run %s started: message_chars=%d prompt=%s", run_id, len(body.message), prompt_label(prompt))
    # Root observation of the trace, and attributes copied to every child (model calls, tool calls).
    with get_client().start_as_current_observation(as_type="agent", name="agent-run",
                                                   input={"question": body.message}) as root, \
            propagate_attributes(user_id=user_id, session_id=session.session_id, trace_name="agent-run",
                                 version=request.app.state.info.version, prompt=prompt):
        yield event("metadata", {"run_id": run_id, "session_id": session.session_id, "trace_id": root.trace_id,
                                 "prompt": prompt_label(prompt)})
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
                    logger.warning("run %s cancelled: client disconnected after %.1f s", run_id,
                                   time.monotonic() - started)
                    root.update(level="WARNING", status_message="client disconnected")
                    return
                if name == "done":
                    logger.info("run %s completed in %.1f s: model_calls=%d input_tokens=%d output_tokens=%d", run_id,
                                data["seconds"], data["model_calls"], data["input_tokens"], data["output_tokens"])
                    root.update(output={"answer": data["answer"], "tools": data["tools"]})  # what evaluators read
                yield event(name, data)
        except asyncio.CancelledError:
            logger.warning("run %s cancelled after %.1f s", run_id, time.monotonic() - started)
            root.update(level="WARNING", status_message="cancelled")
            raise
        except Exception as exc:  # status 200 went out with the first byte: report the failure as an event
            status, detail = run_failure(exc)
            logger.error("run %s failed: %s %r", run_id, status, exc)
            root.update(level="ERROR", status_message=f"{status} {detail}")
            yield event("error", problem(status, detail, request.url.path))
        finally:
            await stream.aclose()
