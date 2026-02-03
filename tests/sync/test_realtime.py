"""Tests for real-time communication (Phase 1)."""

import pytest
from unittest.mock import AsyncMock, Mock

from copyqng.sync.realtime.connection_manager import Connection, ConnectionManager
from copyqng.sync.realtime.events import EventMessage, RealtimeEvent


class TestConnectionManager:
    """Test ConnectionManager class."""

    @pytest.fixture
    def manager(self):
        return ConnectionManager(heartbeat_interval=1)

    @pytest.mark.asyncio
    async def test_connection_tracking(self, manager):
        """Test connection registration and tracking."""
        ws = AsyncMock()
        ws.accept = AsyncMock()

        # Connect
        conn_id = await manager.connect(ws, "device-1")

        assert conn_id in manager.connections
        assert "device-1" in manager.device_connections
        assert manager.get_connection_count() == 1

    @pytest.mark.asyncio
    async def test_disconnect(self, manager):
        """Test disconnection."""
        ws = AsyncMock()
        ws.accept = AsyncMock()

        conn_id = await manager.connect(ws, "device-1")
        await manager.disconnect(conn_id)

        assert conn_id not in manager.connections
        assert "device-1" not in manager.device_connections
        assert manager.get_connection_count() == 0

    @pytest.mark.asyncio
    async def test_broadcast_event(self, manager):
        """Test event broadcasting."""
        ws1 = AsyncMock()
        ws1.accept = AsyncMock()
        ws2 = AsyncMock()
        ws2.accept = AsyncMock()

        await manager.connect(ws1, "device-1")
        await manager.connect(ws2, "device-2")

        # Broadcast
        event = EventMessage(
            type="event",
            event_name=RealtimeEvent.ITEM_CREATED,
            device_id="device-1",
            data={"entity_id": "test-123"},
        )

        count = await manager.broadcast_event(event)

        assert count == 2
        assert ws1.send_json.called
        assert ws2.send_json.called

    @pytest.mark.asyncio
    async def test_exclude_device_broadcast(self, manager):
        """Test broadcasting with device exclusion."""
        ws1 = AsyncMock()
        ws1.accept = AsyncMock()
        ws2 = AsyncMock()
        ws2.accept = AsyncMock()

        await manager.connect(ws1, "device-1")
        await manager.connect(ws2, "device-2")

        # Reset call counts (presence events happen on connect)
        ws1.send_json.reset_mock()
        ws2.send_json.reset_mock()

        event = EventMessage(
            type="event",
            event_name=RealtimeEvent.SYNC_COMPLETED,
            device_id="device-1",
            data={},
        )

        # Broadcast, excluding device-1
        count = await manager.broadcast_event(event, exclude_device="device-1")

        assert count == 1
        assert not ws1.send_json.called
        assert ws2.send_json.called

    @pytest.mark.asyncio
    async def test_send_to_device(self, manager):
        """Test sending to specific device."""
        ws = AsyncMock()
        ws.accept = AsyncMock()

        await manager.connect(ws, "device-1")

        message = EventMessage(
            type="event",
            event_name=RealtimeEvent.SYNC_COMPLETED,
            device_id="server",
            data={},
        )

        count = await manager.send_to_device("device-1", message)

        assert count == 1
        assert ws.send_json.called

    @pytest.mark.asyncio
    async def test_multiple_connections_same_device(self, manager):
        """Test multiple connections for same device."""
        ws1 = AsyncMock()
        ws1.accept = AsyncMock()
        ws2 = AsyncMock()
        ws2.accept = AsyncMock()

        conn1 = await manager.connect(ws1, "device-1")
        conn2 = await manager.connect(ws2, "device-1")

        assert conn1 != conn2
        assert len(manager.device_connections["device-1"]) == 2
        assert manager.get_connection_count() == 2

    @pytest.mark.asyncio
    async def test_get_online_devices(self, manager):
        """Test getting online devices list."""
        ws1 = AsyncMock()
        ws1.accept = AsyncMock()
        ws2 = AsyncMock()
        ws2.accept = AsyncMock()

        await manager.connect(ws1, "device-1")
        await manager.connect(ws2, "device-2")

        online = manager.get_online_devices()

        assert "device-1" in online
        assert "device-2" in online
        assert len(online) == 2


class TestEventMessage:
    """Test EventMessage model."""

    def test_event_message_creation(self):
        """Test creating event message."""
        msg = EventMessage(
            type="event",
            event_name=RealtimeEvent.SYNC_COMPLETED,
            device_id="device-1",
            data={"entity_id": "test"},
        )

        assert msg.type == "event"
        assert msg.event_name == RealtimeEvent.SYNC_COMPLETED
        assert msg.device_id == "device-1"
        assert "entity_id" in msg.data

    def test_event_message_serialization(self):
        """Test JSON serialization."""
        msg = EventMessage(
            type="event",
            event_name=RealtimeEvent.SYNC_COMPLETED,
            device_id="device-1",
            data={},
        )

        data = msg.model_dump()

        assert "type" in data
        assert "event_name" in data
        assert "timestamp" in data
        assert "device_id" in data
        assert "data" in data
