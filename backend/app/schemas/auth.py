"""Schema Auth — payload cho /api/auth/*."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, EmailStr, Field

MIN_PASSWORD_LEN = 10


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=MIN_PASSWORD_LEN, max_length=200)


class LoginIn(BaseModel):
    email: EmailStr
    password: str
    remember: bool = False


class EmailIn(BaseModel):
    email: EmailStr


class TokenIn(BaseModel):
    token: str = Field(min_length=1)


class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=1)
    password: str = Field(min_length=MIN_PASSWORD_LEN, max_length=200)


class UserOut(BaseModel):
    id: str
    email: str
    name: str
    is_superuser: bool = False


class SessionOut(BaseModel):
    access_token: str
    expires_in: int
    user: UserOut


class ProjectRoleOut(BaseModel):
    slug: str
    name: str
    role: str


class MeOut(BaseModel):
    user: UserOut
    projects: list[ProjectRoleOut] = []


class MessageOut(BaseModel):
    message: str
    code: Optional[str] = None
