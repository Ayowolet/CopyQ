"""Automation subsystem: event triggers and action execution."""

from copyqng.automation.actions import Action, ActionExecutor, ActionType
from copyqng.automation.shortcuts import ShortcutManager, get_shortcut_manager
from copyqng.automation.triggers import Trigger, TriggerEvent, TriggerManager, get_trigger_manager

__all__ = [
    "Action",
    "ActionExecutor",
    "ActionType",
    "ShortcutManager",
    "Trigger",
    "TriggerEvent",
    "TriggerManager",
    "get_shortcut_manager",
    "get_trigger_manager",
]
