from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class _LowerEmail(BaseModel):
    @field_validator("email", check_fields=False)
    @classmethod
    def lower_email(cls, value: str) -> str:
        return value.lower()


class UserCreate(_LowerEmail):
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    company_id: int | None = None
    role: Literal["user", "admin"] | None = None


class UserUpdate(_LowerEmail):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    email: EmailStr | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)
    current_password: str | None = Field(default=None, max_length=128)  # só na própria conta
    role: Literal["admin", "user"] | None = None


class LoginBody(_LowerEmail):
    email: EmailStr
    password: str


class UserView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    company_id: int | None
    role: str


class TokenView(BaseModel):
    access_token: str
    token_type: str = "bearer"
