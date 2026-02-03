"""Real-time communication infrastructure for CopyQ-NG sync."""

from copyqng.sync.realtime.connection_manager import (
    Connection,
    ConnectionManager,
)
from copyqng.sync.realtime.events import EventMessage, RealtimeEvent
from copyqng.sync.realtime.presence import PresenceTracker

__all__ = [
    "Connection",
    "ConnectionManager",
    "EventMessage",
    "RealtimeEvent",
    "PresenceTracker",
]
