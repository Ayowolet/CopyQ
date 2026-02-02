"""Event-based trigger system for clipboard automation."""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Any
import re
import structlog

logger = structlog.get_logger(__name__)


class TriggerType(str, Enum):
    """Enumeration of supported trigger event types."""
    CONTENT_ADDED = "content_added"
    CONTENT_DELETED = "content_deleted"
    CONTENT_MATCHES_PATTERN = "content_matches_pattern"
    CONTENT_TYPE = "content_type"
    SOURCE_APP = "source_app"
    SCHEDULED = "scheduled"  # cron-like


@dataclass
class Trigger:
    """Defines when an action should fire."""
    name: str
    trigger_type: TriggerType
    pattern: str = ""  # regex pattern for CONTENT_MATCHES_PATTERN
    content_type: str = ""  # for CONTENT_TYPE trigger
    source_app: str = ""  # for SOURCE_APP trigger
    action_name: str = ""  # which action to invoke
    enabled: bool = True


@dataclass
class TriggerEvent:
    """An event that may match triggers."""
    event_type: TriggerType
    content: str = ""
    content_type: str = ""
    source_app: str = ""
    item_id: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class TriggerManager:
    """Evaluates incoming events against registered triggers."""

    def __init__(self) -> None:
        self._triggers: list[Trigger] = []
        self._handlers: dict[str, Callable[[TriggerEvent], None]] = {}

    def add_trigger(self, trigger: Trigger) -> None:
        """Register a new trigger."""
        self._triggers.append(trigger)
        logger.debug("trigger_added", name=trigger.name, type=trigger.trigger_type)

    def remove_trigger(self, name: str) -> bool:
        """Remove a trigger by name. Returns True if a trigger was removed."""
        before = len(self._triggers)
        self._triggers = [t for t in self._triggers if t.name != name]
        return len(self._triggers) < before

    def register_handler(self, action_name: str, handler: Callable[[TriggerEvent], None]) -> None:
        """Bind an action name to a callable handler."""
        self._handlers[action_name] = handler

    def evaluate(self, event: TriggerEvent) -> list[Trigger]:
        """Return all enabled triggers that match the event."""
        matched: list[Trigger] = []
        for trigger in self._triggers:
            if not trigger.enabled:
                continue
            if trigger.trigger_type != event.event_type:
                continue
            # Additional matching logic per trigger type
            if trigger.trigger_type == TriggerType.CONTENT_MATCHES_PATTERN:
                try:
                    if not re.search(trigger.pattern, event.content, re.IGNORECASE):
                        continue
                except re.error:
                    logger.warning("invalid_trigger_pattern", name=trigger.name, pattern=trigger.pattern)
                    continue
            elif trigger.trigger_type == TriggerType.CONTENT_TYPE:
                if trigger.content_type != event.content_type:
                    continue
            elif trigger.trigger_type == TriggerType.SOURCE_APP:
                if trigger.source_app.lower() not in event.source_app.lower():
                    continue
            matched.append(trigger)
        return matched

    def fire(self, event: TriggerEvent) -> None:
        """Evaluate and invoke all matching trigger handlers."""
        matched = self.evaluate(event)
        for trigger in matched:
            handler = self._handlers.get(trigger.action_name)
            if handler:
                logger.info("trigger_fired", trigger=trigger.name, action=trigger.action_name)
                handler(event)
            else:
                logger.warning("no_handler_for_action", action=trigger.action_name)
