"""What is running (release, model snapshot, prompt version) and who is calling, with today's quota."""
from fastapi import APIRouter, Request

from research_assistant.agent import agent
from research_assistant.api.deps import AccountsDep, CurrentUser, SettingsDep
from research_assistant.schemas import Info, Me

router = APIRouter(tags=["info"])


@router.get("/info")
async def info(request: Request, settings: SettingsDep) -> Info:
    # Session 07: the prompt version the label points to now (it changes when someone moves the label)
    return request.app.state.info.model_copy(update={"prompt": agent.prompt_label(agent.load_prompt(settings))})


@router.get("/me")
async def me(user_id: CurrentUser, accounts: AccountsDep, settings: SettingsDep) -> Me:
    account = await accounts.get(user_id)
    return Me(user_id=user_id, name=account.name, runs_today=await accounts.runs_today(user_id),
              runs_per_day=settings.runs_per_user_per_day)
