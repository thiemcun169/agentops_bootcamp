"""Sign-up and sign-in bodies."""
from pydantic import BaseModel, ConfigDict, Field


class SignupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(pattern=r"^[a-z0-9_]{3,32}$", examples=["alice"])
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(min_length=1, max_length=50, examples=["Alice"])
    invite_code: str | None = Field(default=None, max_length=100)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds


class AuthConfig(BaseModel):
    """Read by the UI before sign-in: which form to show."""
    signup_open: bool
    invite_code_required: bool
