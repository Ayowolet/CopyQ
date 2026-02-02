"""Scriptable actions for clipboard automation."""
from __future__ import annotations
import subprocess
import sys
from pathlib import Path
from typing import Any
import structlog
from copyqng.automation.triggers import TriggerEvent

logger = structlog.get_logger(__name__)


class ActionExecutor:
    """Executes actions: shell commands, Python scripts, clipboard operations."""

    def execute_shell(self, command: str, event: TriggerEvent) -> int:
        """Run a shell command. Substitutes {content}, {type}, {id} placeholders."""
        cmd = command.format(
            content=event.content,
            type=event.content_type,
            id=event.item_id or "",
            source_app=event.source_app,
        )
        logger.info("executing_shell_command", command=cmd)
        try:
            result = subprocess.run(
                cmd, shell=True, capture_output=True, text=True, timeout=30
            )
            if result.returncode != 0:
                logger.warning("shell_command_failed", stderr=result.stderr, returncode=result.returncode)
            return result.returncode
        except subprocess.TimeoutExpired:
            logger.error("shell_command_timeout", command=cmd)
            return -1

    def execute_python_script(self, script_path: str, event: TriggerEvent) -> Any:
        """Execute a Python script, passing event data as locals."""
        path = Path(script_path)
        if not path.exists():
            logger.error("script_not_found", path=str(path))
            return None
        script_globals: dict[str, Any] = {
            "content": event.content,
            "content_type": event.content_type,
            "item_id": event.item_id,
            "source_app": event.source_app,
            "metadata": event.metadata,
        }
        try:
            code = path.read_text(encoding="utf-8")
            exec(code, script_globals)  # noqa: S102
            return script_globals.get("result")
        except Exception:
            logger.exception("script_execution_failed", path=str(path))
            return None

    def copy_to_clipboard(self, text: str) -> None:
        """Copy text to system clipboard."""
        import pyperclip
        pyperclip.copy(text)
        logger.info("copied_to_clipboard", preview=text[:60])

    def notify(self, title: str, message: str) -> None:
        """Show a desktop notification (best-effort, platform-dependent)."""
        import platform
        system = platform.system()
        try:
            if system == "Darwin":
                subprocess.run(
                    ["osascript", "-e", f'display notification "{message}" with title "{title}"'],
                    check=False, capture_output=True, timeout=5,
                )
            elif system == "Linux":
                subprocess.run(
                    ["notify-send", title, message],
                    check=False, capture_output=True, timeout=5,
                )
            elif system == "Windows":
                # Windows: use a PowerShell one-liner
                ps_cmd = (
                    f'[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, System.Runtime.WindowsRuntime]::GetToastNotifier('
                    f'"CopyQ-NG").Show([Windows.UI.Notifications.ToastNotification, Windows.UI.Notifications, System.Runtime.WindowsRuntime]::new('
                    f'[System.Xml.XmlDocument]::new()))'
                )
                subprocess.run(["powershell", "-Command", ps_cmd], check=False, capture_output=True, timeout=5)
            logger.info("notification_sent", title=title)
        except Exception:
            logger.warning("notification_failed", title=title)
