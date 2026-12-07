from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, List, Literal, Optional

from pydantic import BaseModel, EmailStr, Field


class AdminUserStatusUpdate(BaseModel):
    is_active: bool


class AdminUserRoleUpdate(BaseModel):
    role_name: Literal["research_analyst", "researcher", "team_manager", "administrator"]


class ProvisionAdminRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    organization_name: Optional[str] = Field(default=None, max_length=150)


class SystemConfigUpdateRequest(BaseModel):
    llm_provider: Optional[Literal["openai", "gemini", "anthropic", "openai_compatible"]] = None
    llm_model: Optional[str] = Field(default=None, max_length=100)
    web_search_provider: Optional[Literal["tavily", "serper", "brave"]] = None
    allow_dev_extractive_mode: Optional[bool] = None
    chunk_size: Optional[int] = Field(default=None, ge=200, le=2000)
    chunk_overlap: Optional[int] = Field(default=None, ge=0, le=400)
    default_top_k: Optional[int] = Field(default=None, ge=1, le=20)


class SecurityReviewUpdateRequest(BaseModel):
    review_status: Literal["requires_review", "suspicious", "confirmed_benign", "confirmed_incident"]


class SecurityEventResponse(BaseModel):
    id: uuid.UUID
    user_id: Optional[uuid.UUID] = None
    event_type: str
    severity: str
    review_status: str
    description: str
    ip_address: Optional[str] = None
    endpoint: Optional[str] = None
    metadata_json: dict[str, Any] = {}
    created_at: datetime


class NotificationResponse(BaseModel):
    id: uuid.UUID
    category: str
    title: str
    message: str
    severity: str
    link: Optional[str] = None
    is_read: bool
    metadata_json: dict[str, Any] = {}
    created_at: datetime
