"""Service metadata and the error body."""
from pydantic import BaseModel


class Info(BaseModel):
    """What is running: the release, the configured model snapshot and the prompt version (Session 01 manifest)."""
    service: str
    version: str
    app_env: str
    model: str
    prompt: str  # Session 06: the prompt version the label points to at start-up, e.g. "research-assistant v1"
    revision: str | None = None  # Session 04: the Cloud Run revision serving this request (env K_REVISION)
    git_sha: str | None = None  # Session 05: the commit the image was built from (env GIT_SHA, set by deploy.yml)


class Me(BaseModel):
    """The signed-in user, for the UI header. Session 04 adds the daily run quota."""
    user_id: str
    name: str
    runs_today: int | None = None
    runs_per_day: int | None = None


class Problem(BaseModel):
    """RFC 9457 Problem Details: one error body for every failure (media type application/problem+json)."""
    type: str = "about:blank"
    title: str
    status: int
    detail: str
    instance: str
    request_id: str  # extension member: quote it to find the request in the logs
