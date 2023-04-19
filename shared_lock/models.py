from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class AcquireRequest(BaseModel):
    resource: str = Field(..., min_length=1, max_length=512)
    ttl_seconds: int | None = Field(default=None, gt=0, le=86400)


class ReleaseRequest(BaseModel):
    token: UUID


class Lease(BaseModel):
    resource: str
    token: UUID
    expires_at: datetime


class LockStatus(BaseModel):
    resource: str
    locked: bool
    expires_at: datetime | None = None
    source: Literal["redis", "postgres"] | None = None


class ReadinessStatus(BaseModel):
    ready: bool
    dependencies: dict[str, bool]


class ErrorResponse(BaseModel):
    detail: str
