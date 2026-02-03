"""Sync queue manager with priority and retry logic.

This module manages the synchronization queue with:
- Priority-based ordering (high, normal, low)
- Deduplication (one item per entity)
- Exponential backoff with jitter
- Max retry limits
- Database-backed persistence
"""

import random
from datetime import datetime, timedelta, timezone
from enum import IntEnum
from typing import List, Optional
from uuid import uuid4

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from copyqng.storage.database import get_session
from copyqng.storage.models import SyncQueueItem
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class SyncPriority(IntEnum):
    """Sync priority levels (lower number = higher priority)."""

    HIGH = 1  # User-initiated sync, immediate
    NORMAL = 2  # Regular background sync
    LOW = 3  # Low priority items


class SyncQueueManager:
    """Manages sync queue with priority and retry logic.

    Features:
    - Priority queue (HIGH, NORMAL, LOW)
    - Deduplication (one item per entity)
    - Exponential backoff for retries
    - Max retry limits
    - Database persistence

    Example:
        >>> manager = SyncQueueManager()
        >>> manager.enqueue(
        ...     entity_type="clipboard_item",
        ...     entity_id="item-123",
        ...     operation="update",
        ...     priority=SyncPriority.HIGH
        ... )
        >>> item = manager.dequeue()
        >>> if sync_failed:
        ...     manager.mark_failed(item, error="Network timeout")
    """

    def __init__(
        self,
        max_retries: int = 5,
        base_backoff_seconds: int = 5,
        max_backoff_seconds: int = 300,
    ):
        """Initialize sync queue manager.

        Args:
            max_retries: Maximum retry attempts before giving up
            base_backoff_seconds: Initial backoff delay in seconds
            max_backoff_seconds: Maximum backoff delay in seconds
        """
        self.max_retries = max_retries
        self.base_backoff_seconds = base_backoff_seconds
        self.max_backoff_seconds = max_backoff_seconds

        logger.info(
            "sync_queue_manager_initialized",
            max_retries=max_retries,
            base_backoff=base_backoff_seconds,
        )

    def enqueue(
        self,
        entity_type: str,
        entity_id: str,
        operation: str,
        priority: SyncPriority = SyncPriority.NORMAL,
        payload: Optional[str] = None,
        device_id: Optional[str] = None,
    ) -> SyncQueueItem:
        """Add item to sync queue (or update if exists).

        Implements deduplication: If item already exists for the same
        entity, update priority to the higher (lower number) of the two.

        Args:
            entity_type: Type of entity ("tab", "clipboard_item")
            entity_id: Entity UUID
            operation: Operation type ("create", "update", "delete")
            priority: Sync priority
            payload: Optional JSON payload with entity data
            device_id: Device ID that initiated the operation

        Returns:
            SyncQueueItem (new or existing)

        Example:
            >>> item = manager.enqueue(
            ...     entity_type="tab",
            ...     entity_id="tab-123",
            ...     operation="update",
            ...     priority=SyncPriority.HIGH
            ... )
        """
        with get_session() as session:
            # Check for existing item (deduplication)
            existing = session.execute(
                select(SyncQueueItem).where(
                    and_(
                        SyncQueueItem.entity_type == entity_type,
                        SyncQueueItem.entity_id == entity_id,
                        SyncQueueItem.status == "pending",
                    )
                )
            ).scalar_one_or_none()

            if existing:
                # Update existing item with higher priority
                old_priority = existing.priority
                existing.priority = min(existing.priority, priority)
                existing.operation = operation  # Update to latest operation
                existing.payload = payload or existing.payload
                existing.updated_at = datetime.now(timezone.utc)

                # Reset retry count if priority increased
                if existing.priority < old_priority:
                    existing.retry_count = 0
                    existing.next_retry_at = None

                session.commit()
                session.refresh(existing)

                logger.debug(
                    "sync_queue_item_updated",
                    entity_type=entity_type,
                    entity_id=entity_id,
                    old_priority=old_priority,
                    new_priority=existing.priority,
                )

                return existing
            else:
                # Create new item
                item = SyncQueueItem(
                    id=str(uuid4()),
                    entity_type=entity_type,
                    entity_id=entity_id,
                    operation=operation,
                    priority=priority,
                    status="pending",
                    retry_count=0,
                    payload=payload,
                    device_id=device_id,
                    created_at=datetime.now(timezone.utc),
                    updated_at=datetime.now(timezone.utc),
                )

                session.add(item)
                session.commit()
                session.refresh(item)

                logger.info(
                    "sync_queue_item_enqueued",
                    entity_type=entity_type,
                    entity_id=entity_id,
                    operation=operation,
                    priority=priority,
                )

                return item

    def dequeue(self, limit: int = 1) -> List[SyncQueueItem]:
        """Get next items from queue ordered by priority and retry time.

        Returns items that are:
        - Status = "pending"
        - next_retry_at is None or in the past
        - Ordered by: priority ASC, created_at ASC

        Args:
            limit: Maximum number of items to dequeue

        Returns:
            List of SyncQueueItems (may be empty)

        Example:
            >>> items = manager.dequeue(limit=10)
            >>> for item in items:
            ...     process_sync(item)
        """
        with get_session() as session:
            now = datetime.now(timezone.utc)

            # Query for ready items
            stmt = (
                select(SyncQueueItem)
                .where(
                    and_(
                        SyncQueueItem.status == "pending",
                        (
                            SyncQueueItem.next_retry_at.is_(None)
                            | (SyncQueueItem.next_retry_at <= now)
                        ),
                    )
                )
                .order_by(SyncQueueItem.priority, SyncQueueItem.created_at)
                .limit(limit)
            )

            items = list(session.execute(stmt).scalars().all())

            # Mark as processing
            for item in items:
                item.status = "processing"
                item.updated_at = datetime.now(timezone.utc)

            session.commit()

            # Refresh to get updated state
            for item in items:
                session.refresh(item)

            if items:
                logger.debug(
                    "sync_queue_items_dequeued",
                    count=len(items),
                    priorities=[item.priority for item in items],
                )

            return items

    def mark_completed(self, item: SyncQueueItem) -> None:
        """Mark queue item as successfully completed.

        Args:
            item: The queue item to mark as completed

        Example:
            >>> item = manager.dequeue()[0]
            >>> if sync_successful:
            ...     manager.mark_completed(item)
        """
        with get_session() as session:
            # Reattach item to session
            item = session.merge(item)

            item.status = "completed"
            item.completed_at = datetime.now(timezone.utc)
            item.updated_at = datetime.now(timezone.utc)

            session.commit()

            logger.info(
                "sync_queue_item_completed",
                entity_type=item.entity_type,
                entity_id=item.entity_id,
                retry_count=item.retry_count,
            )

    def mark_failed(
        self,
        item: SyncQueueItem,
        error: str,
        retry: bool = True,
    ) -> None:
        """Mark queue item as failed and optionally retry.

        Implements exponential backoff with jitter:
        - Retry 1: 5s + jitter
        - Retry 2: 10s + jitter
        - Retry 3: 20s + jitter
        - Retry 4: 40s + jitter
        - Retry 5: 80s + jitter
        - Max: 300s (5 min)

        Args:
            item: The queue item that failed
            error: Error message
            retry: Whether to retry (True) or mark as failed permanently

        Example:
            >>> item = manager.dequeue()[0]
            >>> try:
            ...     sync_item(item)
            ... except NetworkError as e:
            ...     manager.mark_failed(item, str(e), retry=True)
        """
        with get_session() as session:
            # Reattach item to session
            item = session.merge(item)

            item.retry_count += 1
            item.last_error = error
            item.updated_at = datetime.now(timezone.utc)

            if retry and item.retry_count < self.max_retries:
                # Calculate backoff with exponential + jitter
                backoff = self._calculate_backoff(item.retry_count)
                item.next_retry_at = datetime.now(timezone.utc) + timedelta(seconds=backoff)
                item.status = "pending"

                logger.warning(
                    "sync_queue_item_failed_will_retry",
                    entity_type=item.entity_type,
                    entity_id=item.entity_id,
                    retry_count=item.retry_count,
                    next_retry_at=item.next_retry_at,
                    error=error,
                )
            else:
                # Max retries exceeded or retry disabled
                item.status = "failed"

                logger.error(
                    "sync_queue_item_failed_permanently",
                    entity_type=item.entity_type,
                    entity_id=item.entity_id,
                    retry_count=item.retry_count,
                    error=error,
                )

            session.commit()

    def _calculate_backoff(self, retry_count: int) -> float:
        """Calculate exponential backoff with jitter.

        Formula: min(base * (2 ^ retry_count) + jitter, max)
        Where jitter is random(0, base)

        Args:
            retry_count: Number of retries so far

        Returns:
            Backoff delay in seconds
        """
        # Exponential backoff: base * (2 ^ retry_count)
        backoff = self.base_backoff_seconds * (2 ** (retry_count - 1))

        # Add jitter (random 0-100% of base)
        jitter = random.uniform(0, self.base_backoff_seconds)
        backoff += jitter

        # Cap at max
        backoff = min(backoff, self.max_backoff_seconds)

        return backoff

    def get_queue_stats(self) -> dict:
        """Get statistics about the sync queue.

        Returns:
            Dictionary with queue statistics

        Example:
            >>> stats = manager.get_queue_stats()
            >>> print(f"Pending: {stats['pending']}")
        """
        with get_session() as session:
            # Count by status
            pending = session.execute(
                select(SyncQueueItem).where(SyncQueueItem.status == "pending")
            ).scalars().all()

            processing = session.execute(
                select(SyncQueueItem).where(SyncQueueItem.status == "processing")
            ).scalars().all()

            failed = session.execute(
                select(SyncQueueItem).where(SyncQueueItem.status == "failed")
            ).scalars().all()

            # Count pending by priority
            high_priority = sum(1 for item in pending if item.priority == SyncPriority.HIGH)
            normal_priority = sum(
                1 for item in pending if item.priority == SyncPriority.NORMAL
            )
            low_priority = sum(1 for item in pending if item.priority == SyncPriority.LOW)

            # Count items waiting for retry
            now = datetime.now(timezone.utc)
            waiting_retry = sum(
                1
                for item in pending
                if item.next_retry_at and (
                    item.next_retry_at.replace(tzinfo=timezone.utc) if item.next_retry_at.tzinfo is None else item.next_retry_at
                ) > now
            )

            stats = {
                "pending": len(pending),
                "processing": len(processing),
                "failed": len(failed),
                "pending_high_priority": high_priority,
                "pending_normal_priority": normal_priority,
                "pending_low_priority": low_priority,
                "waiting_retry": waiting_retry,
            }

            logger.debug("sync_queue_stats", **stats)

            return stats

    def clear_completed(self, older_than_days: int = 7) -> int:
        """Clear completed queue items older than specified days.

        Args:
            older_than_days: Remove completed items older than this many days

        Returns:
            Number of items removed

        Example:
            >>> # Clear completed items older than 7 days
            >>> removed = manager.clear_completed(older_than_days=7)
        """
        with get_session() as session:
            cutoff = datetime.now(timezone.utc) - timedelta(days=older_than_days)

            # Find items to delete
            stmt = select(SyncQueueItem).where(
                and_(
                    SyncQueueItem.status == "completed",
                    SyncQueueItem.completed_at < cutoff,
                )
            )

            items = session.execute(stmt).scalars().all()
            count = len(items)

            # Delete items
            for item in items:
                session.delete(item)

            session.commit()

            logger.info(
                "sync_queue_completed_cleared",
                count=count,
                older_than_days=older_than_days,
            )

            return count

    def clear_failed(self) -> int:
        """Clear all permanently failed queue items.

        Returns:
            Number of items removed

        Example:
            >>> removed = manager.clear_failed()
        """
        with get_session() as session:
            items = session.execute(
                select(SyncQueueItem).where(SyncQueueItem.status == "failed")
            ).scalars().all()

            count = len(items)

            for item in items:
                session.delete(item)

            session.commit()

            logger.info("sync_queue_failed_cleared", count=count)

            return count

    def retry_failed(self, item_id: Optional[str] = None) -> int:
        """Retry failed items (reset to pending with priority HIGH).

        Args:
            item_id: Specific item ID to retry, or None for all failed items

        Returns:
            Number of items reset to pending

        Example:
            >>> # Retry all failed items
            >>> retried = manager.retry_failed()
            >>> # Retry specific item
            >>> retried = manager.retry_failed(item_id="item-123")
        """
        with get_session() as session:
            if item_id:
                items = [
                    session.execute(
                        select(SyncQueueItem).where(
                            and_(
                                SyncQueueItem.id == item_id,
                                SyncQueueItem.status == "failed",
                            )
                        )
                    ).scalar_one_or_none()
                ]
                items = [item for item in items if item is not None]
            else:
                items = list(
                    session.execute(
                        select(SyncQueueItem).where(SyncQueueItem.status == "failed")
                    ).scalars().all()
                )

            count = len(items)

            for item in items:
                item.status = "pending"
                item.priority = SyncPriority.HIGH  # Give it high priority
                item.retry_count = 0  # Reset retry count
                item.next_retry_at = None
                item.last_error = None
                item.updated_at = datetime.now(timezone.utc)

            session.commit()

            logger.info("sync_queue_failed_retried", count=count)

            return count
