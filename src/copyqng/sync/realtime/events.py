"""Real-time event definitions and models."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict

from pydantic import BaseModel, Field


class RealtimeEvent(str, Enum):
    """Real-time event types."""

    # Sync Events
    SYNC_STARTED = "sync_started"
    SYNC_COMPLETED = "sync_completed"
    SYNC_FAILED = "sync_failed"

    # Item Events
    ITEM_CREATED = "item_created"
    ITEM_UPDATED = "item_updated"
    ITEM_DELETED = "item_deleted"

    # Tab Events
    TAB_CREATED = "tab_created"
    TAB_UPDATED = "tab_updated"
    TAB_DELETED = "tab_deleted"

    # Conflict Events
    CONFLICT_DETECTED = "conflict_detected"
    CONFLICT_RESOLVED = "conflict_resolved"

    # Presence Events
    DEVICE_CONNECTED = "device_connected"
    DEVICE_DISCONNECTED = "device_disconnected"
    DEVICE_STATUS_CHANGED = "device_status_changed"

    # Queue Events
    QUEUE_STATUS_CHANGED = "queue_status_changed"


class EventMessage(BaseModel):
    """WebSocket event message.

    Carries metadata only - never encrypted payloads.
    Maintains zero-knowledge architecture.
    """

    type: str = Field(..., description="Message type: event, presence, ping, pong, system")
    event_name: str = Field(..., description="Event name")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    device_id: str = Field(..., description="Source device ID")
    data: Dict[str, Any] = Field(default_factory=dict, description="Event data (metadata only)")

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat(),
        }
