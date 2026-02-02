"""Auto-clear rules for sensitive clipboard items.

This module provides automatic clearing of clipboard items based on:
- Time-based rules (clear after N minutes)
- Content-based rules (clear if contains sensitive patterns)
- Application-based rules (clear items from specific apps)
"""

import asyncio
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from copyqng.config.settings import get_settings
from copyqng.core.item_manager import get_item_manager
from copyqng.security.sanitizer import detect_sensitive_patterns
from copyqng.storage.repositories import ItemRepository
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class AutoClearRule:
    """Base class for auto-clear rules."""

    def should_clear(self, item: any) -> bool:
        """Check if item should be cleared.

        Args:
            item: ClipboardItem to check

        Returns:
            True if should be cleared, False otherwise
        """
        raise NotImplementedError


class TimeBasedAutoClearRule(AutoClearRule):
    """Time-based auto-clear rule."""

    def __init__(self, minutes: int) -> None:
        """Initialize time-based rule.

        Args:
            minutes: Clear items older than this many minutes
        """
        self.minutes = minutes

    def should_clear(self, item: any) -> bool:
        """Check if item is older than threshold.

        Args:
            item: ClipboardItem

        Returns:
            True if should be cleared
        """
        if self.minutes <= 0:
            return False

        now = datetime.now(timezone.utc)
        age = now - item.created_at.replace(tzinfo=timezone.utc)

        return age > timedelta(minutes=self.minutes)


class ContentBasedAutoClearRule(AutoClearRule):
    """Content-based auto-clear rule for sensitive data."""

    def __init__(self) -> None:
        """Initialize content-based rule."""
        self.settings = get_settings()

    def should_clear(self, item: any) -> bool:
        """Check if item contains sensitive content.

        Args:
            item: ClipboardItem

        Returns:
            True if contains sensitive patterns
        """
        # Get item text content
        with ItemRepository() as repo:
            data = repo.get_item_data(item.id, "text/plain")

        if not data:
            return False

        text = data.get("text/plain", b"").decode("utf-8", errors="ignore")

        # Check for sensitive patterns
        sensitive_types = detect_sensitive_patterns(text)

        return len(sensitive_types) > 0


class AppBasedAutoClearRule(AutoClearRule):
    """Application-based auto-clear rule."""

    def __init__(self, app_names: List[str]) -> None:
        """Initialize app-based rule.

        Args:
            app_names: List of application names to clear items from
        """
        self.app_names = [app.lower() for app in app_names]

    def should_clear(self, item: any) -> bool:
        """Check if item is from specified app.

        Args:
            item: ClipboardItem

        Returns:
            True if from specified app
        """
        if not item.source_app:
            return False

        return item.source_app.lower() in self.app_names


class AutoClearManager:
    """Manages auto-clear rules and execution."""

    def __init__(self) -> None:
        """Initialize auto-clear manager."""
        self.settings = get_settings()
        self.item_manager = get_item_manager()
        self.rules: List[AutoClearRule] = []
        self._running = False
        self._task: Optional[asyncio.Task] = None

        # Initialize default rules
        self._init_default_rules()

    def _init_default_rules(self) -> None:
        """Initialize default rules from settings."""
        # Time-based rule
        if self.settings.auto_clear_after_minutes > 0:
            self.add_rule(TimeBasedAutoClearRule(self.settings.auto_clear_after_minutes))

        # Content-based rule (always active for sensitive content)
        self.add_rule(ContentBasedAutoClearRule())

    def add_rule(self, rule: AutoClearRule) -> None:
        """Add an auto-clear rule.

        Args:
            rule: AutoClearRule instance
        """
        self.rules.append(rule)
        logger.info("auto_clear_rule_added", rule_type=type(rule).__name__)

    def remove_all_rules(self) -> None:
        """Remove all auto-clear rules."""
        self.rules.clear()
        logger.info("auto_clear_rules_cleared")

    async def start(self) -> None:
        """Start auto-clear background task."""
        if self._running:
            logger.warning("auto_clear_already_running")
            return

        self._running = True
        self._task = asyncio.create_task(self._clear_loop())
        logger.info("auto_clear_started")

    async def _clear_loop(self) -> None:
        """Background loop for auto-clearing items."""
        check_interval = 60  # Check every minute

        while self._running:
            try:
                await self.check_and_clear()
                await asyncio.sleep(check_interval)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("auto_clear_error", error=str(e), exc_info=True)
                await asyncio.sleep(check_interval)

    async def check_and_clear(self) -> int:
        """Check all items and clear those matching rules.

        Returns:
            Number of items cleared
        """
        if not self.rules:
            return 0

        cleared_count = 0

        # Get all items from all tabs (simplified - in production, optimize this)
        with ItemRepository() as repo:
            from copyqng.core.tab_manager import get_tab_manager

            tab_manager = get_tab_manager()
            tabs = tab_manager.list_tabs()

            for tab in tabs:
                items = repo.list_by_tab(tab.id, limit=1000)

                for item in items:
                    # Skip pinned items
                    if item.is_pinned:
                        continue

                    # Check all rules
                    should_clear = any(rule.should_clear(item) for rule in self.rules)

                    if should_clear:
                        success = self.item_manager.delete_item(item.id)
                        if success:
                            cleared_count += 1
                            logger.debug("auto_cleared_item", item_id=item.id, tab_name=tab.name)

        if cleared_count > 0:
            logger.info("auto_clear_completed", cleared=cleared_count)

        return cleared_count

    def stop(self) -> None:
        """Stop auto-clear background task."""
        if not self._running:
            return

        self._running = False

        if self._task:
            self._task.cancel()
            self._task = None

        logger.info("auto_clear_stopped")


# Global auto-clear manager
_auto_clear_manager: Optional[AutoClearManager] = None


def get_auto_clear_manager() -> AutoClearManager:
    """Get global auto-clear manager instance.

    Returns:
        AutoClearManager instance
    """
    global _auto_clear_manager
    if _auto_clear_manager is None:
        _auto_clear_manager = AutoClearManager()
    return _auto_clear_manager
