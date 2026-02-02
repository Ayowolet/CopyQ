"""Automation subsystem: event triggers and action execution."""
from copyqng.automation.triggers import TriggerManager
from copyqng.automation.actions import ActionExecutor

__all__ = [
    "TriggerManager",
    "ActionExecutor",
]
