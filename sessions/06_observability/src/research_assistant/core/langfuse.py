"""The process's Langfuse client (Session 06): one trace per run, and the prompt.

Created once at start-up; later code calls `get_client()` and gets the same client. It adds a span processor to the
TracerProvider of core/telemetry.py and exports only the agent's spans (its default filter), not the HTTP ones.
https://langfuse.com/docs/observability/sdk/overview
"""
from importlib.metadata import version

from langfuse import Langfuse

from research_assistant.core.config import Settings


def init_langfuse(settings: Settings) -> Langfuse:
    """Without keys (the tests) tracing is off and nothing is sent."""
    return Langfuse(public_key=settings.langfuse_public_key.get_secret_value() or None,
                    secret_key=settings.langfuse_secret_key.get_secret_value() or None,
                    base_url=settings.langfuse_base_url,
                    environment=settings.langfuse_tracing_environment,  # development | production
                    release=version("research-assistant"),             # the app release on every trace
                    tracing_enabled=bool(settings.langfuse_public_key.get_secret_value()))
