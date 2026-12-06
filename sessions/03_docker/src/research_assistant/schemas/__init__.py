"""The API contract: request and response bodies. FastAPI turns them into the OpenAPI schema shown at /docs."""
from research_assistant.schemas.sessions import Message, RunRequest, Session, SessionDetail
from research_assistant.schemas.system import Info, Me, Problem

__all__ = ["Info", "Me", "Message", "Problem", "RunRequest", "Session", "SessionDetail"]
