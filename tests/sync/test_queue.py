"""Tests for sync queue and retry logic (Phase 4).

This module tests:
- SyncQueueManager: Priority queue with retry logic
- SyncQueueProcessor: Background queue processing
- Exponential backoff with jitter
- Deduplication and max retry limits
"""

import asyncio
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pytest

from copyqng.storage.database import get_session, init_database
from copyqng.storage.models import SyncQueueItem
from copyqng.sync.queue import SyncPriority, SyncQueueManager, SyncQueueProcessor


@pytest.fixture(autouse=True)
def clean_queue():
    """Clean the sync queue before each test."""
    with get_session() as session:
        # Delete all queue items
        items = session.query(SyncQueueItem).all()
        for item in items:
            session.delete(item)
        session.commit()
    yield
    # Clean up after test as well
    with get_session() as session:
        items = session.query(SyncQueueItem).all()
        for item in items:
            session.delete(item)
        session.commit()


class TestSyncQueueManager:
    """Test sync queue manager."""

    def test_enqueue_new_item(self):
        """Test enqueueing a new item."""
        manager = SyncQueueManager()

        item = manager.enqueue(
            entity_type="tab",
            entity_id=str(uuid4()),
            operation="create",
            priority=SyncPriority.HIGH,
            device_id="device-123",
        )

        assert item.id is not None
        assert item.entity_type == "tab"
        assert item.operation == "create"
        assert item.priority == SyncPriority.HIGH
        assert item.status == "pending"
        assert item.retry_count == 0
        assert item.device_id == "device-123"

    def test_enqueue_duplicate_updates_priority(self):
        """Test that duplicate enqueue updates priority."""
        manager = SyncQueueManager()
        entity_id = str(uuid4())

        # Enqueue with normal priority
        item1 = manager.enqueue(
            entity_type="tab",
            entity_id=entity_id,
            operation="update",
            priority=SyncPriority.NORMAL,
        )

        # Enqueue same item with high priority
        item2 = manager.enqueue(
            entity_type="tab",
            entity_id=entity_id,
            operation="update",
            priority=SyncPriority.HIGH,
        )

        # Should be same item with updated priority
        assert item1.id == item2.id
        assert item2.priority == SyncPriority.HIGH

    def test_enqueue_duplicate_keeps_higher_priority(self):
        """Test that duplicate enqueue keeps higher (lower number) priority."""
        manager = SyncQueueManager()
        entity_id = str(uuid4())

        # Enqueue with high priority
        item1 = manager.enqueue(
            entity_type="tab",
            entity_id=entity_id,
            operation="update",
            priority=SyncPriority.HIGH,
        )

        # Enqueue same item with lower priority
        item2 = manager.enqueue(
            entity_type="tab",
            entity_id=entity_id,
            operation="update",
            priority=SyncPriority.LOW,
        )

        # Should keep HIGH priority
        assert item2.priority == SyncPriority.HIGH

    def test_dequeue_returns_by_priority(self):
        """Test that dequeue returns items by priority."""
        manager = SyncQueueManager()

        # Enqueue items with different priorities
        low_item = manager.enqueue(
            entity_type="tab",
            entity_id=str(uuid4()),
            operation="update",
            priority=SyncPriority.LOW,
        )

        high_item = manager.enqueue(
            entity_type="tab",
            entity_id=str(uuid4()),
            operation="update",
            priority=SyncPriority.HIGH,
        )

        normal_item = manager.enqueue(
            entity_type="tab",
            entity_id=str(uuid4()),
            operation="update",
            priority=SyncPriority.NORMAL,
        )

        # Dequeue should return high priority first
        items = manager.dequeue(limit=3)

        assert len(items) == 3
        assert items[0].id == high_item.id
        assert items[1].id == normal_item.id
        assert items[2].id == low_item.id

    def test_dequeue_marks_as_processing(self):
        """Test that dequeue marks items as processing."""
        manager = SyncQueueManager()

        item = manager.enqueue(
            entity_type="tab",
            entity_id=str(uuid4()),
            operation="update",
        )

        items = manager.dequeue(limit=1)

        assert len(items) == 1
        assert items[0].status == "processing"

    def test_dequeue_respects_limit(self):
        """Test that dequeue respects the limit."""
        manager = SyncQueueManager()

        # Enqueue 5 items
        for _ in range(5):
            manager.enqueue(
                entity_type="tab",
                entity_id=str(uuid4()),
                operation="update",
            )

        # Dequeue with limit 3
        items = manager.dequeue(limit=3)

        assert len(items) == 3

    def test_dequeue_skips_future_retry(self):
        """Test that dequeue skips items with future retry time."""
        manager = SyncQueueManager()

        item = manager.enqueue(
            entity_type="tab",
            entity_id=str(uuid4()),
            operation="update",
        )

        # Mark as failed (will set future retry time)
        manager.mark_failed(item, error="Test error", retry=True)

        # Dequeue should return empty (item is waiting for retry)
        items = manager.dequeue(limit=10)

        assert len(items) == 0

    def test_mark_completed(self):
        """Test marking item as completed."""
        manager = SyncQueueManager()

        item = manager.enqueue(
            entity_type="tab",
            entity_id=str(uuid4()),
            operation="update",
        )

        # Dequeue and mark completed
        items = manager.dequeue(limit=1)
        manager.mark_completed(items[0])

        # Should no longer be in queue
        pending = manager.dequeue(limit=10)
        assert len(pending) == 0

        # Check stats
        stats = manager.get_queue_stats()
        assert stats["pending"] == 0

    def test_mark_failed_with_retry(self):
        """Test marking item as failed with retry."""
        manager = SyncQueueManager(max_retries=3)

        item = manager.enqueue(
            entity_type="tab",
            entity_id=str(uuid4()),
            operation="update",
        )

        items = manager.dequeue(limit=1)
        item = items[0]

        # Mark as failed
        manager.mark_failed(item, error="Network timeout", retry=True)

        # Should still be pending with increased retry count
        stats = manager.get_queue_stats()
        assert stats["pending"] == 1
        assert stats["waiting_retry"] == 1

    def test_mark_failed_without_retry(self):
        """Test marking item as failed permanently."""
        manager = SyncQueueManager()

        item = manager.enqueue(
            entity_type="tab",
            entity_id=str(uuid4()),
            operation="update",
        )

        items = manager.dequeue(limit=1)
        manager.mark_failed(items[0], error="Invalid data", retry=False)

        # Should be marked as failed
        stats = manager.get_queue_stats()
        assert stats["failed"] == 1

    def test_mark_failed_max_retries_exceeded(self):
        """Test that max retries marks item as permanently failed."""
        manager = SyncQueueManager(max_retries=2)

        item = manager.enqueue(
            entity_type="tab",
            entity_id=str(uuid4()),
            operation="update",
        )

        # Fail twice (should still retry)
        for _ in range(2):
            items = manager.dequeue(limit=1)
            if items:
                manager.mark_failed(items[0], error="Test", retry=True)

        # Third failure should mark as permanently failed
        # But first we need to wait or manually reset retry time
        # Let's just dequeue and fail without checking retry time
        from copyqng.storage.database import get_session
        from sqlalchemy import select

        with get_session() as session:
            queue_item = session.execute(
                select(SyncQueueItem).where(SyncQueueItem.entity_id == item.entity_id)
            ).scalar_one()

            # Reset retry time to allow dequeue
            queue_item.next_retry_at = None
            session.commit()

        items = manager.dequeue(limit=1)
        if items:
            manager.mark_failed(items[0], error="Test", retry=True)

        stats = manager.get_queue_stats()
        assert stats["failed"] == 1

    def test_exponential_backoff_calculation(self):
        """Test exponential backoff calculation."""
        manager = SyncQueueManager(base_backoff_seconds=5, max_backoff_seconds=60)

        # Test backoff increases exponentially
        backoff1 = manager._calculate_backoff(1)
        backoff2 = manager._calculate_backoff(2)
        backoff3 = manager._calculate_backoff(3)

        # Should be roughly: 5, 10, 20 (with jitter 0-5)
        assert 5 <= backoff1 <= 10
        assert 10 <= backoff2 <= 15
        assert 20 <= backoff3 <= 25

        # Test max backoff cap
        backoff_large = manager._calculate_backoff(10)
        assert backoff_large <= 60

    def test_get_queue_stats(self):
        """Test getting queue statistics."""
        manager = SyncQueueManager()

        # Enqueue items with different priorities
        manager.enqueue(
            entity_type="tab",
            entity_id=str(uuid4()),
            operation="update",
            priority=SyncPriority.HIGH,
        )

        manager.enqueue(
            entity_type="tab",
            entity_id=str(uuid4()),
            operation="update",
            priority=SyncPriority.NORMAL,
        )

        manager.enqueue(
            entity_type="tab",
            entity_id=str(uuid4()),
            operation="update",
            priority=SyncPriority.LOW,
        )

        stats = manager.get_queue_stats()

        assert stats["pending"] == 3
        assert stats["pending_high_priority"] == 1
        assert stats["pending_normal_priority"] == 1
        assert stats["pending_low_priority"] == 1
        assert stats["processing"] == 0
        assert stats["failed"] == 0

    def test_clear_completed(self):
        """Test clearing completed items."""
        manager = SyncQueueManager()

        # Create and complete an item
        item = manager.enqueue(
            entity_type="tab",
            entity_id=str(uuid4()),
            operation="update",
        )

        items = manager.dequeue(limit=1)
        manager.mark_completed(items[0])

        # Manually set completed_at to old date
        from copyqng.storage.database import get_session
        from sqlalchemy import select
        from datetime import timedelta

        with get_session() as session:
            queue_item = session.execute(
                select(SyncQueueItem).where(SyncQueueItem.id == item.id)
            ).scalar_one()

            queue_item.completed_at = datetime.now(timezone.utc) - timedelta(days=10)
            session.commit()

        # Clear old completed items
        removed = manager.clear_completed(older_than_days=7)

        assert removed == 1

    def test_clear_failed(self):
        """Test clearing failed items."""
        manager = SyncQueueManager()

        item = manager.enqueue(
            entity_type="tab",
            entity_id=str(uuid4()),
            operation="update",
        )

        items = manager.dequeue(limit=1)
        manager.mark_failed(items[0], error="Test", retry=False)

        # Clear failed items
        removed = manager.clear_failed()

        assert removed == 1

        stats = manager.get_queue_stats()
        assert stats["failed"] == 0

    def test_retry_failed_single_item(self):
        """Test retrying a specific failed item."""
        manager = SyncQueueManager()

        item = manager.enqueue(
            entity_type="tab",
            entity_id=str(uuid4()),
            operation="update",
        )

        items = manager.dequeue(limit=1)
        manager.mark_failed(items[0], error="Test", retry=False)

        # Retry specific item
        retried = manager.retry_failed(item_id=item.id)

        assert retried == 1

        stats = manager.get_queue_stats()
        assert stats["failed"] == 0
        assert stats["pending"] >= 1

    def test_retry_failed_all_items(self):
        """Test retrying all failed items."""
        manager = SyncQueueManager()

        # Create and fail multiple items
        for _ in range(3):
            item = manager.enqueue(
                entity_type="tab",
                entity_id=str(uuid4()),
                operation="update",
            )
            items = manager.dequeue(limit=1)
            manager.mark_failed(items[0], error="Test", retry=False)

        # Retry all failed items
        retried = manager.retry_failed()

        assert retried == 3

        stats = manager.get_queue_stats()
        assert stats["failed"] == 0
        assert stats["pending"] >= 3


@pytest.mark.asyncio
class TestSyncQueueProcessor:
    """Test sync queue processor."""

    async def test_processor_initialization(self):
        """Test processor initialization."""

        async def dummy_handler(item):
            return True

        processor = SyncQueueProcessor(
            sync_handler=dummy_handler,
            batch_size=5,
            interval_seconds=1.0,
        )

        assert processor.batch_size == 5
        assert processor.interval_seconds == 1.0
        assert not processor.is_running()

    async def test_processor_start_stop(self):
        """Test starting and stopping processor."""

        async def dummy_handler(item):
            return True

        processor = SyncQueueProcessor(sync_handler=dummy_handler)

        await processor.start()
        assert processor.is_running()

        await processor.stop()
        assert not processor.is_running()

    async def test_processor_processes_items(self):
        """Test that processor processes queued items."""
        manager = SyncQueueManager()
        processed_items = []

        async def test_handler(item):
            processed_items.append(item.id)
            return True

        processor = SyncQueueProcessor(
            sync_handler=test_handler,
            queue_manager=manager,
            batch_size=10,
            interval_seconds=0.1,
        )

        # Enqueue items
        item1 = manager.enqueue(
            entity_type="tab",
            entity_id=str(uuid4()),
            operation="update",
        )

        item2 = manager.enqueue(
            entity_type="tab",
            entity_id=str(uuid4()),
            operation="update",
        )

        # Start processor
        await processor.start()

        # Wait for processing
        await asyncio.sleep(0.5)

        # Stop processor
        await processor.stop()

        # Check that items were processed
        assert item1.id in processed_items
        assert item2.id in processed_items

    async def test_processor_handles_handler_failure(self):
        """Test that processor handles handler failures gracefully."""
        manager = SyncQueueManager()

        async def failing_handler(item):
            raise ValueError("Test error")

        processor = SyncQueueProcessor(
            sync_handler=failing_handler,
            queue_manager=manager,
            interval_seconds=0.1,
        )

        # Enqueue item
        manager.enqueue(
            entity_type="tab",
            entity_id=str(uuid4()),
            operation="update",
        )

        # Start processor
        await processor.start()

        # Wait for processing
        await asyncio.sleep(0.5)

        # Stop processor
        await processor.stop()

        # Item should be marked as failed with error
        stats = manager.get_queue_stats()
        # Should be pending (with retry) or processing
        assert stats["pending"] + stats["processing"] >= 1

    async def test_processor_marks_completed_on_success(self):
        """Test that processor marks items as completed on success."""
        manager = SyncQueueManager()

        async def success_handler(item):
            return True

        processor = SyncQueueProcessor(
            sync_handler=success_handler,
            queue_manager=manager,
            interval_seconds=0.1,
        )

        # Enqueue item
        manager.enqueue(
            entity_type="tab",
            entity_id=str(uuid4()),
            operation="update",
        )

        # Process one item
        processed = await processor.process_one()

        assert processed is True

        # Should be completed
        stats = manager.get_queue_stats()
        assert stats["pending"] == 0

    async def test_processor_marks_failed_on_false_return(self):
        """Test that processor marks items as failed when handler returns False."""
        manager = SyncQueueManager()

        async def failure_handler(item):
            return False

        processor = SyncQueueProcessor(
            sync_handler=failure_handler,
            queue_manager=manager,
            interval_seconds=0.1,
        )

        # Enqueue item
        manager.enqueue(
            entity_type="tab",
            entity_id=str(uuid4()),
            operation="update",
        )

        # Process one item
        await processor.process_one()

        # Should be pending with retry scheduled
        stats = manager.get_queue_stats()
        assert stats["waiting_retry"] >= 1

    async def test_process_one_returns_false_when_empty(self):
        """Test that process_one returns False when queue is empty."""
        manager = SyncQueueManager()

        async def dummy_handler(item):
            return True

        processor = SyncQueueProcessor(
            sync_handler=dummy_handler,
            queue_manager=manager,
        )

        # Process with empty queue
        processed = await processor.process_one()

        assert processed is False


class TestIntegration:
    """Integration tests for queue system."""

    def test_complete_sync_flow(self):
        """Test complete sync flow from enqueue to completion."""
        manager = SyncQueueManager(max_retries=3, base_backoff_seconds=1)

        # Enqueue multiple items with different priorities
        high_item = manager.enqueue(
            entity_type="tab",
            entity_id=str(uuid4()),
            operation="create",
            priority=SyncPriority.HIGH,
        )

        normal_item = manager.enqueue(
            entity_type="clipboard_item",
            entity_id=str(uuid4()),
            operation="update",
            priority=SyncPriority.NORMAL,
        )

        # Dequeue items
        items = manager.dequeue(limit=10)

        assert len(items) == 2
        assert items[0].priority == SyncPriority.HIGH
        assert items[1].priority == SyncPriority.NORMAL

        # Simulate successful sync
        manager.mark_completed(items[0])

        # Simulate failed sync with retry
        manager.mark_failed(items[1], error="Temporary error", retry=True)

        # Check stats
        stats = manager.get_queue_stats()
        assert stats["pending"] == 1
        assert stats["waiting_retry"] == 1

    def test_deduplication_workflow(self):
        """Test deduplication workflow."""
        manager = SyncQueueManager()
        entity_id = str(uuid4())

        # User makes multiple rapid edits
        for i in range(5):
            manager.enqueue(
                entity_type="tab",
                entity_id=entity_id,
                operation="update",
                priority=SyncPriority.NORMAL if i < 4 else SyncPriority.HIGH,
            )

        # Should only have one item with highest priority
        items = manager.dequeue(limit=10)
        assert len(items) == 1
        assert items[0].priority == SyncPriority.HIGH
        assert items[0].entity_id == entity_id
