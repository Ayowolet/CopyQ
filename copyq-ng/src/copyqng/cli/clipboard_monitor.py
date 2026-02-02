"""Clipboard monitor: polls for changes and stores new items."""
from __future__ import annotations
import asyncio
import hashlib
import time
from typing import Any
import structlog

logger = structlog.get_logger(__name__)


async def get_clipboard_content() -> str | None:
    """Get current clipboard content (non-blocking via executor)."""
    import pyperclip
    loop = asyncio.get_running_loop()
    try:
        content = await loop.run_in_executor(None, pyperclip.paste)
        return content if content else None
    except Exception:
        logger.warning("clipboard_read_failed")
        return None


async def run_monitor(
    duration: int | None = None,
    quiet: bool = False,
    interval_ms: int = 50,
) -> None:
    """Main monitor loop. Polls clipboard every interval_ms.

    Stores new items in the database via ClipboardRepository.
    Uses ContentClassifier to determine content_type.
    Checks deduplication by hash before inserting.
    """
    from copyqng.app.settings import AppSettings
    from copyqng.database.engine import create_engine_instance
    from copyqng.database.session import create_session_factory
    from copyqng.database.repositories.clipboard_repo import ClipboardRepository
    from copyqng.database.repositories.tab_repo import TabRepository
    from copyqng.intelligence.classifier import ContentClassifier
    from copyqng.models.clipboard_item import ClipboardItem

    settings = AppSettings()
    engine = create_engine_instance(settings.database.url, pool_size=settings.database.pool_size)
    session_factory = create_session_factory(engine)
    clip_repo = ClipboardRepository(session_factory)
    tab_repo = TabRepository(session_factory)
    classifier = ContentClassifier()

    last_hash: str | None = None
    start_time = time.monotonic()

    if not quiet:
        logger.info("monitor_started", interval_ms=interval_ms, duration=duration)

    # Ensure default tab exists
    await tab_repo.ensure_default_tab()

    while True:
        content = await get_clipboard_content()
        if content:
            current_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
            if current_hash != last_hash:
                # New content detected
                last_hash = current_hash
                # Check if already in DB
                existing = await clip_repo.get_by_hash(current_hash)
                if existing is None:
                    # Classify
                    result = classifier.classify(content)
                    # Get default tab
                    default_tab = await tab_repo.ensure_default_tab()
                    # Create item
                    item = ClipboardItem(
                        content=content,
                        content_type=result.primary_type.value,
                        content_hash=current_hash,
                        size_bytes=len(content.encode("utf-8")),
                        tab_id=default_tab.id,
                    )
                    await clip_repo.create(item)
                    if not quiet:
                        logger.info(
                            "item_captured",
                            type=result.primary_type.value,
                            size=item.size_bytes,
                            preview=content[:60],
                        )

        # Check duration
        if duration is not None and (time.monotonic() - start_time) >= duration:
            break

        await asyncio.sleep(interval_ms / 1000.0)

    await engine.dispose()
    if not quiet:
        logger.info("monitor_stopped")
