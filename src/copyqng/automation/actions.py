"""Predefined actions for automation."""

import re
import subprocess
from collections.abc import Callable
from enum import Enum
from typing import Any, Optional

from copyqng.core.item_manager import get_item_manager
from copyqng.security.sanitizer import sanitize_url
from copyqng.storage.repositories import ItemRepository, TagRepository
from copyqng.utils.content_detection import ContentType, detect_content_types
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class ActionType(Enum):
    """Available action types."""

    SANITIZE_URL = "sanitize_url"
    FORMAT_CODE = "format_code"
    AUTO_TAG = "auto_tag"
    SEND_TO_APP = "send_to_app"
    RUN_COMMAND = "run_command"
    SHOW_NOTIFICATION = "show_notification"


class Action:
    """A single automation action."""

    def __init__(
        self,
        name: str,
        action_type: ActionType,
        params: Optional[dict[str, Any]] = None,
    ) -> None:
        """Initialize action.

        Args:
            name: Action name
            action_type: Type of action
            params: Action parameters
        """
        self.name = name
        self.action_type = action_type
        self.params = params or {}

    def execute(self, context: dict[str, Any]) -> Any:
        """Execute the action.

        Args:
            context: Execution context (e.g., item_id, content, etc.)

        Returns:
            Action result
        """
        executor = get_action_executor()
        return executor.execute_action(self, context)


class ActionExecutor:
    """Executes automation actions."""

    def __init__(self) -> None:
        """Initialize action executor."""
        self.item_manager = get_item_manager()

        # Map action types to handlers
        self.handlers: dict[ActionType, Callable] = {
            ActionType.SANITIZE_URL: self._sanitize_url,
            ActionType.FORMAT_CODE: self._format_code,
            ActionType.AUTO_TAG: self._auto_tag,
            ActionType.SEND_TO_APP: self._send_to_app,
            ActionType.RUN_COMMAND: self._run_command,
            ActionType.SHOW_NOTIFICATION: self._show_notification,
        }

        logger.info("action_executor_initialized")

    def execute_action(self, action: Action, context: dict[str, Any]) -> Any:
        """Execute an action.

        Args:
            action: Action to execute
            context: Execution context

        Returns:
            Action result
        """
        try:
            handler = self.handlers.get(action.action_type)

            if not handler:
                logger.error("unknown_action_type", action_type=action.action_type)
                return None

            logger.debug("executing_action", action=action.name, type=action.action_type.value)

            result = handler(action.params, context)

            logger.debug("action_executed", action=action.name)

            return result

        except Exception as e:
            logger.error(
                "action_execution_failed",
                action=action.name,
                error=str(e),
                exc_info=True,
            )
            return None

    def _sanitize_url(self, params: dict[str, Any], context: dict[str, Any]) -> bool:
        """Sanitize URLs in clipboard item.

        Args:
            params: Action parameters
            context: Execution context

        Returns:
            True if sanitized, False otherwise
        """
        item_id = context.get("item_id")

        if not item_id:
            return False

        with ItemRepository() as repo:
            item_data = repo.get_item_data(item_id, "text/plain")

            if not item_data or "text/plain" not in item_data:
                return False

            text = item_data["text/plain"].decode("utf-8", errors="ignore")

            # Find and sanitize URLs
            url_pattern = re.compile(
                r"https?://(?:www\.)?[-a-zA-Z0-9@:%._\+~#=]{1,256}\.[a-zA-Z0-9()]{1,6}\b"
                r"(?:[-a-zA-Z0-9()@:%_\+.~#?&/=]*)"
            )

            def replace_url(match: re.Match) -> str:
                url = match.group(0)
                return sanitize_url(url)

            sanitized = url_pattern.sub(replace_url, text)

            if sanitized != text:
                # Update item data
                repo.update_item_data(item_id, {"text/plain": sanitized.encode("utf-8")})
                logger.info("urls_sanitized", item_id=item_id)
                return True

        return False

    def _format_code(self, params: dict[str, Any], context: dict[str, Any]) -> bool:
        """Format code snippets.

        Args:
            params: Action parameters (formatter: "black", "prettier", etc.)
            context: Execution context

        Returns:
            True if formatted, False otherwise
        """
        item_id = context.get("item_id")
        formatter = params.get("formatter", "black")

        if not item_id:
            return False

        with ItemRepository() as repo:
            item_data = repo.get_item_data(item_id, "text/plain")

            if not item_data or "text/plain" not in item_data:
                return False

            text = item_data["text/plain"].decode("utf-8", errors="ignore")

            # Detect if it's code
            content_types = detect_content_types(text)

            if ContentType.CODE not in content_types:
                return False

            # Format based on formatter
            try:
                if formatter == "black" and "python" in text.lower():
                    result = subprocess.run(
                        ["black", "-"],
                        input=text.encode("utf-8"),
                        capture_output=True,
                        timeout=5,
                    )

                    if result.returncode == 0:
                        formatted = result.stdout.decode("utf-8")
                        repo.update_item_data(item_id, {"text/plain": formatted.encode("utf-8")})
                        logger.info("code_formatted", item_id=item_id, formatter=formatter)
                        return True

            except Exception as e:
                logger.error("code_formatting_failed", error=str(e))

        return False

    def _auto_tag(self, params: dict[str, Any], context: dict[str, Any]) -> bool:
        """Automatically tag items based on content.

        Args:
            params: Action parameters
            context: Execution context

        Returns:
            True if tagged, False otherwise
        """
        item_id = context.get("item_id")

        if not item_id:
            return False

        with ItemRepository() as repo:
            item_data = repo.get_item_data(item_id, "text/plain")

            if not item_data or "text/plain" not in item_data:
                return False

            text = item_data["text/plain"].decode("utf-8", errors="ignore")

            # Detect content types
            content_types = detect_content_types(text)

            # Add tags based on content types
            with TagRepository() as tag_repo:
                for content_type in content_types:
                    tag_name = content_type.value
                    tag_repo.add_tag(item_id, tag_name)

            logger.info("item_auto_tagged", item_id=item_id, tags=len(content_types))
            return True

        return False

    def _send_to_app(self, params: dict[str, Any], context: dict[str, Any]) -> bool:
        """Send item content to external application.

        Args:
            params: Action parameters (app: application command)
            context: Execution context

        Returns:
            True if sent, False otherwise
        """
        item_id = context.get("item_id")
        app = params.get("app")

        if not item_id or not app:
            return False

        with ItemRepository() as repo:
            item_data = repo.get_item_data(item_id, "text/plain")

            if not item_data or "text/plain" not in item_data:
                return False

            text = item_data["text/plain"].decode("utf-8", errors="ignore")

            try:
                # Run command with text as input
                result = subprocess.run(
                    app.split(),
                    input=text.encode("utf-8"),
                    capture_output=True,
                    timeout=10,
                )

                logger.info("sent_to_app", item_id=item_id, app=app, success=result.returncode == 0)
                return result.returncode == 0

            except Exception as e:
                logger.error("send_to_app_failed", error=str(e))

        return False

    def _run_command(self, params: dict[str, Any], context: dict[str, Any]) -> bool:
        """Run a shell command.

        Args:
            params: Action parameters (command: shell command)
            context: Execution context

        Returns:
            True if succeeded, False otherwise
        """
        command = params.get("command")

        if not command:
            return False

        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                timeout=10,
            )

            logger.info("command_executed", command=command, success=result.returncode == 0)
            return result.returncode == 0

        except Exception as e:
            logger.error("command_execution_failed", command=command, error=str(e))

        return False

    def _show_notification(self, params: dict[str, Any], context: dict[str, Any]) -> bool:
        """Show a system notification.

        Args:
            params: Action parameters (title, message)
            context: Execution context

        Returns:
            True if shown, False otherwise
        """
        title = params.get("title", "CopyQ-NG")
        message = params.get("message", "Notification")

        try:
            # Platform-specific notifications
            import sys

            if sys.platform == "darwin":
                # macOS notification
                subprocess.run(
                    [
                        "osascript",
                        "-e",
                        f'display notification "{message}" with title "{title}"',
                    ],
                    timeout=5,
                )
            elif sys.platform.startswith("linux"):
                # Linux notification
                subprocess.run(["notify-send", title, message], timeout=5)

            logger.info("notification_shown", title=title)
            return True

        except Exception as e:
            logger.error("notification_failed", error=str(e))

        return False


# Global action executor instance
_action_executor: Optional[ActionExecutor] = None


def get_action_executor() -> ActionExecutor:
    """Get global action executor instance.

    Returns:
        ActionExecutor instance
    """
    global _action_executor
    if _action_executor is None:
        _action_executor = ActionExecutor()
    return _action_executor
