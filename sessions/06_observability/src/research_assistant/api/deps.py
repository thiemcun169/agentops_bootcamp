"""Dependencies: settings, the signed-in user, the objects built at start-up, the session ownership check, the quota.

Declared as `Annotated[type, Depends(fn)]` aliases so every route reads the same way and tests can replace any of
them with `app.dependency_overrides[fn] = fake`.
"""
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from research_assistant.core.config import Settings, get_settings
from research_assistant.core.logging import session_id_var, user_id_var
from research_assistant.core.security import decode_access_token
from research_assistant.schemas import RunRequest, Session
from research_assistant.services.accounts import Accounts, seconds_to_reset
from research_assistant.services.sessions import SessionStore

SettingsDep = Annotated[Settings, Depends(get_settings)]

bearer = HTTPBearer(auto_error=False)  # reads "Authorization: Bearer <token>"; adds the Authorize button to /docs


def get_accounts(request: Request) -> Accounts:
    return request.app.state.accounts


AccountsDep = Annotated[Accounts, Depends(get_accounts)]


async def get_current_user(request: Request, settings: SettingsDep, accounts: AccountsDep,
                           cred: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> str:
    """The user_id comes from the signed token, never from the request body."""
    claims = decode_access_token(cred.credentials, settings) if cred else None
    account = await accounts.get(claims[0]) if claims else None
    if account is None or account.token_version != claims[1]:  # bad/expired token, account deleted, or signed out
        raise HTTPException(401, "Missing, invalid or expired token", headers={"WWW-Authenticate": "Bearer"})
    user_id = account.user_id
    user_id_var.set(user_id)  # every log line of this request now carries user_id
    request.state.user_id = user_id  # read back by the request_id middleware for its own log line
    return user_id


CurrentUser = Annotated[str, Depends(get_current_user)]


def get_agent(request: Request):
    return request.app.state.agent  # built once in lifespan


def get_sessions(request: Request) -> SessionStore:
    return request.app.state.sessions


Agent = Annotated[object, Depends(get_agent)]
Sessions = Annotated[SessionStore, Depends(get_sessions)]


async def get_owned_session(session_id: UUID, user_id: CurrentUser, sessions: Sessions) -> Session:
    """session_id is a path parameter typed UUID: "/v1/sessions/abc" is a 422 before this code runs."""
    session = await sessions.get(user_id, str(session_id))
    if session is None:  # same answer for "does not exist" and "belongs to someone else"
        raise HTTPException(404, f"Session {session_id} not found")
    session_id_var.set(session.session_id)
    return session


OwnedSession = Annotated[Session, Depends(get_owned_session)]


async def take_run(body: RunRequest, session: OwnedSession, user_id: CurrentUser, settings: SettingsDep,
                   accounts: AccountsDep) -> None:
    """Count the run before the stream starts, so a refused run is a 429 response, not an event inside a 200.
    It depends on the body and the session: FastAPI calls it only if both are valid, so a 422 or 404 costs nothing."""
    over = await accounts.take_run(user_id, settings.runs_per_user_per_day, settings.runs_per_day)
    if over:
        limit = (f"{settings.runs_per_user_per_day} runs per user" if over == "user"
                 else f"{settings.runs_per_day} runs for all users")
        raise HTTPException(429, f"Daily limit reached ({limit}). It resets at 00:00 UTC.",
                            headers={"Retry-After": str(seconds_to_reset())})


RunAllowed = Depends(take_run)
