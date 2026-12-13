"""Accounts: sign up, sign in (OAuth2 password flow, so the Authorize button of /docs works too), sign out."""
import logging
import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm

from research_assistant.api.deps import AccountsDep, CurrentUser, SettingsDep
from research_assistant.core.security import create_access_token, hash_password, verify_password
from research_assistant.schemas import AuthConfig, Me, SignupRequest, Token
from research_assistant.services.accounts import Account

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)


@router.get("/config")
async def auth_config(settings: SettingsDep, accounts: AccountsDep) -> AuthConfig:
    return AuthConfig(signup_open=await accounts.count() < settings.max_users,
                      invite_code_required=bool(settings.invite_code.get_secret_value()))


@router.post("/signup", status_code=201)
async def signup(body: SignupRequest, settings: SettingsDep, accounts: AccountsDep) -> Me:
    code = settings.invite_code.get_secret_value()
    if code and not secrets.compare_digest((body.invite_code or "").encode(), code.encode()):
        raise HTTPException(403, "Sign-up needs a valid invite code")
    if await accounts.count() >= settings.max_users:
        raise HTTPException(403, "Sign-up is closed: the maximum number of accounts is reached")
    if not await accounts.create(Account(body.username, body.name, hash_password(body.password))):
        raise HTTPException(409, f"Username {body.username} is already taken")
    logger.info("account created: %s", body.username)
    return Me(user_id=body.username, name=body.name)


@router.post("/token")
async def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], settings: SettingsDep,
                accounts: AccountsDep) -> Token:
    username = form.username.strip().lower()
    if wait := await accounts.locked_for(username):  # checked before the password: a locked name cannot be guessed
        raise HTTPException(429, "Too many failed sign-ins. Try again later.", headers={"Retry-After": str(wait)})
    account = await accounts.get(username)
    if not verify_password(form.password, account.password_hash if account else None):
        await accounts.sign_in_failed(username, settings.sign_in_max_failures, settings.sign_in_lock_minutes)
        logger.warning("sign-in failed")  # the username is not logged: it may be a mistyped password
        raise HTTPException(401, "Incorrect username or password", headers={"WWW-Authenticate": "Bearer"})
    await accounts.sign_in_succeeded(username)
    token, expires_in = create_access_token(account.user_id, account.token_version, settings)
    return Token(access_token=token, expires_in=expires_in)


@router.post("/logout", status_code=204)
async def logout(user_id: CurrentUser, accounts: AccountsDep) -> None:
    """Sign out everywhere: every token of this user issued so far is refused from now on."""
    await accounts.revoke_tokens(user_id)
