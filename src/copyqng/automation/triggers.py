"""Event trigger system for automation."""

import importlib.util
from collections.abc import Callable
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from copyqng.config.settings import get_settings
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class TriggerEvent(Enum):
    """Available trigger events."""

    CLIPBOARD_CHANGE = "clipboard_change"
    ITEM_ADDED = "item_added"
    APP_START = "app_start"
    APP_EXIT = "app_exit"
    ITEM_DELETED = "item_deleted"
    TAB_CHANGED = "tab_changed"


class Trigger:
    """A single trigger with event and action."""

    def __init__(
        self,
        name: str,
        event: TriggerEvent,
        action: Callable,
        enabled: bool = True,
    ) -> None:
        """Initialize trigger.

        Args:
            name: Trigger name
            event: Event to trigger on
            action: Action to execute
            enabled: Whether trigger is enabled
        """
        self.name = name
        self.event = event
        self.action = action
        self.enabled = enabled

    def execute(self, event_data: dict[str, Any]) -> None:
        """Execute trigger action.

        Args:
            event_data: Data from the event
        """
        if not self.enabled:
            return

        try:
            logger.debug("trigger_executing", trigger=self.name, event=self.event.value)
            self.action(event_data)
            logger.debug("trigger_executed", trigger=self.name)

        except Exception as e:
            logger.error(
                "trigger_execution_failed",
                trigger=self.name,
                error=str(e),
                exc_info=True,
            )


class TriggerManager:
    """Manages event triggers and automation."""

    def __init__(self) -> None:
        """Initialize trigger manager."""
        self.settings = get_settings()
        self.triggers: dict[TriggerEvent, list[Trigger]] = {event: [] for event in TriggerEvent}

        # Load scripts from config directory
        self._load_scripts()

        logger.info("trigger_manager_initialized")

    def add_trigger(self, trigger: Trigger) -> None:
        """Add a trigger.

        Args:
            trigger: Trigger to add
        """
        self.triggers[trigger.event].append(trigger)
        logger.info("trigger_added", name=trigger.name, event=trigger.event.value)

    def remove_trigger(self, name: str) -> None:
        """Remove a trigger by name.

        Args:
            name: Trigger name
        """
        for event_triggers in self.triggers.values():
            event_triggers[:] = [t for t in event_triggers if t.name != name]

        logger.info("trigger_removed", name=name)

    def emit_event(self, event: TriggerEvent, event_data: Optional[dict[str, Any]] = None) -> None:
        """Emit an event and execute all matching triggers.

        Args:
            event: Event type
            event_data: Event data
        """
        if event_data is None:
            event_data = {}

        logger.debug("event_emitted", event=event.value, data_keys=list(event_data.keys()))

        # Execute all triggers for this event
        for trigger in self.triggers.get(event, []):
            trigger.execute(event_data)

    def _load_scripts(self) -> None:
        """Load trigger scripts from config directory."""
        scripts_dir = self.settings.get_config_dir() / "scripts"

        if not scripts_dir.exists():
            logger.debug("scripts_directory_not_found", path=str(scripts_dir))
            return

        # Find all .py files
        script_files = list(scripts_dir.glob("*.py"))

        logger.info("loading_scripts", count=len(script_files))

        for script_file in script_files:
            try:
                self._load_script(script_file)
            except Exception as e:
                logger.error(
                    "script_load_failed",
                    script=script_file.name,
                    error=str(e),
                    exc_info=True,
                )

    def _load_script(self, script_path: Path) -> None:
        """Load a single script file.

        Args:
            script_path: Path to script file

        Script should define a register() function that receives the trigger manager.
        Example:
            def register(trigger_manager):
                def my_action(event_data):
                    print(f"Got event: {event_data}")

                trigger = Trigger(
                    name="my_trigger",
                    event=TriggerEvent.CLIPBOARD_CHANGE,
                    action=my_action
                )
                trigger_manager.add_trigger(trigger)
        """
        try:
            # Load module
            spec = importlib.util.spec_from_file_location(script_path.stem, script_path)
            if not spec or not spec.loader:
                return

            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            # Call register function if it exists
            if hasattr(module, "register"):
                module.register(self)
                logger.info("script_loaded", script=script_path.name)
            else:
                logger.warning(
                    "script_missing_register",
                    script=script_path.name,
                )

        except Exception as e:
            logger.error(
                "script_load_error",
                script=script_path.name,
                error=str(e),
                exc_info=True,
            )


# Global trigger manager instance
_trigger_manager: Optional[TriggerManager] = None


def get_trigger_manager() -> TriggerManager:
    """Get global trigger manager instance.

    Returns:
        TriggerManager instance
    """
    global _trigger_manager
    if _trigger_manager is None:
        _trigger_manager = TriggerManager()
    return _trigger_manager
