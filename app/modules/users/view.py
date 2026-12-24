from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.types import Name


class _LowerEmail(BaseModel):
    @field_validator("email", check_fields=False)
    @classmethod
    def lower_email(cls, value: str) -> str:
        return value.lower()


class UserCreate(_LowerEmail):
    name: Name = Field(max_length=200)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    company_id: int | None = None
    role: Literal["user", "admin"] | None = None


class UserUpdate(_LowerEmail):
    name: Name | None = Field(default=None, max_length=200)
    email: EmailStr | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)
    current_password: str | None = Field(default=None, max_length=128)  # só na própria conta
    role: Literal["admin", "user"] | None = None
    is_active: bool | None = None


class LoginBody(_LowerEmail):
    email: EmailStr
    password: str = Field(max_length=128)


class EmailChangeRequest(_LowerEmail):
    email: EmailStr
    current_password: str = Field(max_length=128)


class EmailChangeConfirm(BaseModel):
    token: str = Field(max_length=100)


class ForgotPassword(_LowerEmail):
    email: EmailStr


class ResetPassword(BaseModel):
    token: str = Field(max_length=100)
    password: str = Field(min_length=8, max_length=128)


class MessageView(BaseModel):
    detail: str


class UserView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    company_id: int | None
    role: str
    is_active: bool


class TokenView(BaseModel):
    access_token: str
    token_type: str = "bearer"
