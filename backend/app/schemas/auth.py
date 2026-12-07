from __future__ import annotations

import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator


class SignupRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)
    organization_name: Optional[str] = Field(default=None, max_length=150)
    role: str = Field(default="researcher")
    terms_accepted: bool

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, v: str) -> str:
        if not any(c.isupper() for c in v) or not any(c.islower() for c in v) or not any(
            c.isdigit() for c in v
        ):
            raise ValueError(
                "Password must contain at least one uppercase letter, one lowercase letter, and one digit."
            )
        return v

    @model_validator(mode="after")
    def validate_passwords_and_terms(self) -> "SignupRequest":
        if self.password != self.confirm_password:
            raise ValueError("Password and confirm password do not match.")
        if not self.terms_accepted:
            raise ValueError("You must accept the Terms and Conditions.")
        return self


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: Optional[str] = None


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10)
    new_password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)

    @model_validator(mode="after")
    def match_passwords(self) -> "ResetPasswordRequest":
        if self.new_password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        return self


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=10)


class ResendVerificationRequest(BaseModel):
    email: EmailStr


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)

    @model_validator(mode="after")
    def match_passwords(self) -> "ChangePasswordRequest":
        if self.new_password != self.confirm_password:
            raise ValueError("New passwords do not match.")
        return self


class UpdateProfileRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    memory_consent: Optional[bool] = None


class UserPublicResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    organization_name: Optional[str] = None
    full_name: str
    email: EmailStr
    is_active: bool
    is_verified: bool
    memory_consent: bool
    roles: List[str]
    primary_role: str
    permissions: List[str]
    last_login_at: Optional[datetime] = None
    created_at: datetime


class AuthTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    csrf_token: str
    user: UserPublicResponse


class SignupResponse(BaseModel):
    message: str
    user: UserPublicResponse
    verification_required: bool = True
    dev_verification_token: Optional[str] = None
