import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr


# -- Responses --


class LeadCreatedResponse(BaseModel):
    id: uuid.UUID
    state: str
    created_at: datetime


class ResumeInfo(BaseModel):
    filename: str
    content_type: str | None
    size_bytes: int | None
    download_url: str


class LeadSummary(BaseModel):
    id: uuid.UUID
    first_name: str
    last_name: str
    email: str
    state: str
    created_at: datetime

    model_config = {"from_attributes": True}


class LeadDetail(BaseModel):
    id: uuid.UUID
    first_name: str
    last_name: str
    email: str
    state: str
    created_at: datetime
    updated_at: datetime
    reached_out_at: datetime | None
    resume: ResumeInfo

    model_config = {"from_attributes": True}


class LeadListResponse(BaseModel):
    items: list[LeadSummary]
    total: int
    limit: int
    offset: int


class LeadUpdateResponse(BaseModel):
    id: uuid.UUID
    state: str
    reached_out_at: datetime | None
    updated_at: datetime

    model_config = {"from_attributes": True}


# -- Requests --


class LeadUpdateRequest(BaseModel):
    state: str
