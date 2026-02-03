"""Integration tests for event propagation (Phase 4)."""

import asyncio
import pytest
from unittest.mock import AsyncMock, Mock, patch

from copyqng.sync.client.coordinator import SyncCoordinator
from copyqng.sync.client.websocket_client import WebSocketClient
from copyqng.sync.queue.manager import SyncPriority, SyncQueueManager
from copyqng.sync.queue.processor import SyncQueueProcessor
from copyqng.sync.realtime.events import EventMessage, RealtimeEvent


class TestEventPropagation:
    """Test event propagation between server and clients."""

    @pytest.fixture
    def clean_queue_manager(self):
        """Create a clean queue manager."""
        manager = SyncQueueManager()
        # Clear any existing items
        manager.clear_completed(older_than_days=0)
        # Clear failed items too
        from copyqng.storage.database import get_session
        with get_session() as session:
            from copyqng.storage.models import SyncQueueItem
            session.query(SyncQueueItem).delete()
            session.commit()
        return manager

    @pytest.mark.asyncio
    async def test_queue_processor_emits_events(self, clean_queue_manager):
        """Test that queue processor emits events when processing items."""
        queue_manager = clean_queue_manager
        events_received = []

        # Event callback
        async def event_callback(event_name: str, data: dict):
            events_received.append({"event_name": event_name, "data": data})

        # Sync handler that succeeds
        async def sync_handler(item):
            return True

        processor = SyncQueueProcessor(
            sync_handler=sync_handler,
            queue_manager=queue_manager,
            event_callback=event_callback,
        )

        # Enqueue an item
        queue_manager.enqueue(
            entity_type="clipboard_item",
            entity_id="test-123",
            operation="push",
            priority=SyncPriority.NORMAL,
        )

        # Process one item
        processed = await processor.process_one()

        assert processed is True
        assert len(events_received) == 1
        assert events_received[0]["event_name"] == "sync_queue_item_completed"
        assert events_received[0]["data"]["entity_id"] == "test-123"

    @pytest.mark.asyncio
    async def test_queue_processor_emits_failure_events(self, clean_queue_manager):
        """Test that queue processor emits events on failure."""
        queue_manager = clean_queue_manager
        events_received = []

        async def event_callback(event_name: str, data: dict):
            events_received.append({"event_name": event_name, "data": data})

        # Sync handler that fails
        async def sync_handler(item):
            return False

        processor = SyncQueueProcessor(
            sync_handler=sync_handler,
            queue_manager=queue_manager,
            event_callback=event_callback,
        )

        queue_manager.enqueue(
            entity_type="clipboard_item",
            entity_id="test-456",
            operation="push",
            priority=SyncPriority.NORMAL,
        )

        await processor.process_one()

        assert len(events_received) == 1
        assert events_received[0]["event_name"] == "sync_queue_item_failed"
        assert events_received[0]["data"]["entity_id"] == "test-456"
        assert "error" in events_received[0]["data"]

    @pytest.mark.asyncio
    async def test_queue_processor_emits_error_events(self, clean_queue_manager):
        """Test that queue processor emits events when exceptions occur."""
        queue_manager = clean_queue_manager
        events_received = []

        async def event_callback(event_name: str, data: dict):
            events_received.append({"event_name": event_name, "data": data})

        # Sync handler that raises exception
        async def sync_handler(item):
            raise ValueError("Test error")

        processor = SyncQueueProcessor(
            sync_handler=sync_handler,
            queue_manager=queue_manager,
            event_callback=event_callback,
        )

        queue_manager.enqueue(
            entity_type="clipboard_item",
            entity_id="test-789",
            operation="push",
            priority=SyncPriority.NORMAL,
        )

        await processor.process_one()

        assert len(events_received) == 1
        assert events_received[0]["event_name"] == "sync_queue_item_failed"
        assert "ValueError: Test error" in events_received[0]["data"]["error"]

    @pytest.mark.asyncio
    async def test_coordinator_triggers_pull_on_sync_event(self, clean_queue_manager):
        """Test that coordinator triggers pull when receiving sync_completed event."""
        # Setup
        rest_client = Mock()
        queue_manager = clean_queue_manager
        ws_client = WebSocketClient("ws://localhost:8000", "test-device")

        coordinator = SyncCoordinator(
            rest_client=rest_client,
            ws_client=ws_client,
            queue_manager=queue_manager,
        )

        # Simulate receiving sync_completed event
        await coordinator._on_sync_completed(
            {
                "entity_type": "clipboard_item",
                "entity_id": "remote-item-123",
                "operation": "create",
            }
        )

        # Verify pull was queued
        stats = queue_manager.get_queue_stats()
        assert stats["pending"] == 1

        # Get the queued item
        items = queue_manager.dequeue(limit=1)
        assert len(items) == 1
        assert items[0].operation == "pull"
        assert items[0].entity_id == "remote-item-123"
        assert items[0].priority == SyncPriority.HIGH.value

    @pytest.mark.asyncio
    async def test_coordinator_handles_item_events(self, clean_queue_manager):
        """Test that coordinator handles item_created/updated/deleted events."""
        rest_client = Mock()
        queue_manager = clean_queue_manager
        ws_client = WebSocketClient("ws://localhost:8000", "test-device")

        coordinator = SyncCoordinator(
            rest_client=rest_client,
            ws_client=ws_client,
            queue_manager=queue_manager,
        )

        # Test item_created
        await coordinator._on_item_created(
            {
                "entity_type": "clipboard_item",
                "entity_id": "item-1",
            }
        )

        # Test item_updated
        await coordinator._on_item_updated(
            {
                "entity_type": "clipboard_item",
                "entity_id": "item-2",
            }
        )

        # Test item_deleted
        await coordinator._on_item_deleted(
            {
                "entity_type": "clipboard_item",
                "entity_id": "item-3",
            }
        )

        # All should trigger pulls
        stats = queue_manager.get_queue_stats()
        assert stats["pending"] == 3

    @pytest.mark.asyncio
    async def test_event_message_validation(self):
        """Test EventMessage model validation."""
        from datetime import datetime, timezone

        # Valid message
        msg = EventMessage(
            type="event",
            event_name=RealtimeEvent.SYNC_COMPLETED,
            device_id="test-device",
            data={"entity_id": "test-123"},
        )

        assert msg.type == "event"
        assert msg.event_name == RealtimeEvent.SYNC_COMPLETED
        assert msg.device_id == "test-device"
        assert msg.data["entity_id"] == "test-123"
        assert isinstance(msg.timestamp, datetime)

    @pytest.mark.asyncio
    async def test_sync_event_types(self):
        """Test all sync-related event types."""
        from datetime import datetime, timezone

        # Test various event types
        event_types = [
            RealtimeEvent.SYNC_STARTED,
            RealtimeEvent.SYNC_COMPLETED,
            RealtimeEvent.SYNC_FAILED,
            RealtimeEvent.ITEM_CREATED,
            RealtimeEvent.ITEM_UPDATED,
            RealtimeEvent.ITEM_DELETED,
            RealtimeEvent.CONFLICT_DETECTED,
            RealtimeEvent.CONFLICT_RESOLVED,
        ]

        for event_type in event_types:
            msg = EventMessage(
                type="event",
                event_name=event_type,
                device_id="test",
                data={},
            )
            assert msg.event_name == event_type

    @pytest.mark.asyncio
    async def test_presence_event_types(self):
        """Test presence-related event types."""
        presence_events = [
            RealtimeEvent.DEVICE_CONNECTED,
            RealtimeEvent.DEVICE_DISCONNECTED,
            RealtimeEvent.DEVICE_STATUS_CHANGED,
        ]

        for event_type in presence_events:
            msg = EventMessage(
                type="presence",
                event_name=event_type,
                device_id="test",
                data={},
            )
            assert msg.event_name == event_type
            assert msg.type == "presence"
