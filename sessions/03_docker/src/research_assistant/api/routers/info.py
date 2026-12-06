"""What is running (release, model snapshot, prompt version) and who is calling."""
from fastapi import APIRouter, Request

from research_assistant.api.deps import CurrentUser
from research_assistant.schemas import Info, Me

router = APIRouter(tags=["info"])


@router.get("/info")
async def info(request: Request) -> Info:
    return request.app.state.info  # computed once at start-up


@router.get("/me")
async def me(user_id: CurrentUser) -> Me:
    return Me(user_id=user_id, name=user_id)  # demo tokens carry no display name
