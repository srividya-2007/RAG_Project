from __future__ import annotations

import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class TeamCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    description: Optional[str] = Field(default=None, max_length=1000)


class TeamMemberAddRequest(BaseModel):
    user_id: uuid.UUID
    role_in_team: str = Field(default="member", max_length=64)


class TeamTaskAssignRequest(BaseModel):
    assignee_id: uuid.UUID
    title: str = Field(min_length=3, max_length=255)
    query: str = Field(min_length=3, max_length=4000)
    mode: str = Field(default="deep")
    category: str = Field(default="team_assignment", max_length=64)


class TeamMemberInfo(BaseModel):
    user_id: uuid.UUID
    full_name: str
    email: str
    primary_role: str
    role_in_team: str
    joined_at: datetime


class TeamResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    description: Optional[str] = None
    manager_id: Optional[uuid.UUID] = None
    created_at: datetime
    members: List[TeamMemberInfo] = []
