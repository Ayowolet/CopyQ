"""Pydantic models for sync server API."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class DeviceRegisterRequest(BaseModel):
    """Device registration request."""

    device_name: str = Field(..., min_length=1, max_length=255)
    device_type: str = Field(..., min_length=1, max_length=50)
    public_key: str = Field(..., min_length=1)


class DeviceRegisterResponse(BaseModel):
    """Device registration response."""

    device_id: str
    device_name: str
    registered_at: datetime


class SyncRequest(BaseModel):
    """Sync upload request."""

    entity_type: str = Field(..., pattern="^(tab|clipboard_item)$")
    entity_id: str
    operation: str = Field(..., pattern="^(create|update|delete)$")
    encrypted_data: str  # Base64 encoded encrypted payload
    checksum: str
    vector_clock: str  # JSON encoded
    device_id: str


class SyncResponse(BaseModel):
    """Sync upload response."""

    success: bool
    entity_id: str
    server_version: int
    conflict: bool = False
    conflict_data: Optional[str] = None


class SyncPullRequest(BaseModel):
    """Sync pull request."""

    entity_type: str = Field(..., pattern="^(tab|clipboard_item)$")
    since_version: Optional[int] = None
    device_id: str


class SyncPullResponse(BaseModel):
    """Sync pull response."""

    items: list[dict]
    latest_version: int
