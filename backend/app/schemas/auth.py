from typing import Annotated

from pydantic import AfterValidator, BaseModel, EmailStr, Field, field_validator

from app.schemas.common import validate_timezone

Password = Annotated[str, Field(min_length=10, max_length=128)]


class SignupRequest(BaseModel):
    email: EmailStr
    password: Password
    display_name: Annotated[str, Field(min_length=1, max_length=80)]
    timezone: Annotated[str, AfterValidator(validate_timezone)] = "UTC"

    @field_validator("display_name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name cannot be blank")
        return v


class LoginRequest(BaseModel):
    email: EmailStr
    # Login does not enforce the signup length policy, only a sane upper bound.
    password: Annotated[str, Field(min_length=1, max_length=128)]


class ChangePasswordRequest(BaseModel):
    current_password: Annotated[str, Field(min_length=1, max_length=128)]
    new_password: Password


class DeleteAccountRequest(BaseModel):
    password: Annotated[str, Field(min_length=1, max_length=128)]
    confirm: Annotated[str, Field(description='Must be the literal string "DELETE"')]


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=10, max_length=300)


class CsrfResponse(BaseModel):
    csrf_token: str
