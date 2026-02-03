"""WebSocket connection manager for real-time sync events."""

import asyncio
from collections import defaultdict
from datetime import datetime, timezone
from typing import Dict, Optional, Set
from uuid import uuid4

from fastapi import WebSocket

from copyqng.sync.realtime.events import EventMessage, RealtimeEvent
from copyqng.sync.realtime.presence import PresenceTracker
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class Connection:
    """Represents an active WebSocket connection."""

    def __init__(
        self,
        websocket: WebSocket,
        device_id: str,
        connection_id: str,
    ):
        self.websocket = websocket
        self.device_id = device_id
        self.connection_id = connection_id
        self.connected_at = datetime.now(timezone.utc)
        self.last_ping = datetime.now(timezone.utc)
        self.subscriptions: Set[str] = set()


class ConnectionManager:
    """Manages WebSocket connections and broadcasts events.

    Features:
    - Connection lifecycle management
    - Event broadcasting (all devices, specific device, entity subscribers)
    - Presence tracking integration
    - Heartbeat monitoring
    """

    def __init__(self, heartbeat_interval: int = 30):
        """Initialize connection manager.

        Args:
            heartbeat_interval: Seconds between heartbeat checks
        """
        self.connections: Dict[str, Connection] = {}  # connection_id -> Connection
        self.device_connections: Dict[str, Set[str]] = defaultdict(set)  # device_id -> connection_ids
        self.heartbeat_interval = heartbeat_interval
        self._heartbeat_task: Optional[asyncio.Task] = None
        self.presence_tracker = PresenceTracker()

        logger.info("connection_manager_initialized")

    async def connect(
        self,
        websocket: WebSocket,
        device_id: str,
    ) -> str:
        """Register new WebSocket connection.

        Args:
            websocket: WebSocket connection
            device_id: Device ID

        Returns:
            Connection ID
        """
        await websocket.accept()

        connection_id = str(uuid4())
        connection = Connection(websocket, device_id, connection_id)

        self.connections[connection_id] = connection
        self.device_connections[device_id].add(connection_id)

        # Track presence
        self.presence_tracker.device_connected(device_id, connection_id)

        logger.info(
            "websocket_connected",
            device_id=device_id,
            connection_id=connection_id,
        )

        # Broadcast presence event
        await self.broadcast_event(
            EventMessage(
                type="presence",
                event_name=RealtimeEvent.DEVICE_CONNECTED,
                device_id=device_id,
                data={"device_id": device_id},
            ),
            exclude_device=device_id,
        )

        # Start heartbeat if not running
        if not self._heartbeat_task:
            self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())

        return connection_id

    async def disconnect(self, connection_id: str) -> None:
        """Unregister WebSocket connection.

        Args:
            connection_id: Connection ID to disconnect
        """
        if connection_id not in self.connections:
            return

        connection = self.connections[connection_id]
        device_id = connection.device_id

        # Remove connection
        del self.connections[connection_id]
        self.device_connections[device_id].discard(connection_id)

        # Update presence (returns True if device is now fully offline)
        is_fully_offline = self.presence_tracker.device_disconnected(
            device_id, connection_id
        )

        # If no more connections for device, broadcast disconnect
        if not self.device_connections[device_id]:
            del self.device_connections[device_id]

        # Broadcast disconnect event only if device is fully offline
        if is_fully_offline:
            await self.broadcast_event(
                EventMessage(
                    type="presence",
                    event_name=RealtimeEvent.DEVICE_DISCONNECTED,
                    device_id=device_id,
                    data={"device_id": device_id},
                )
            )

        logger.info(
            "websocket_disconnected",
            device_id=device_id,
            connection_id=connection_id,
        )

    async def send_to_device(
        self,
        device_id: str,
        message: EventMessage,
    ) -> int:
        """Send message to all connections for a device.

        Args:
            device_id: Target device ID
            message: Event message to send

        Returns:
            Number of connections sent to
        """
        connection_ids = self.device_connections.get(device_id, set())
        sent_count = 0

        for conn_id in list(connection_ids):
            if conn_id in self.connections:
                try:
                    await self.connections[conn_id].websocket.send_json(
                        message.model_dump()
                    )
                    sent_count += 1
                except Exception as e:
                    logger.error(
                        "websocket_send_failed",
                        connection_id=conn_id,
                        error=str(e),
                    )
                    await self.disconnect(conn_id)

        return sent_count

    async def broadcast_event(
        self,
        message: EventMessage,
        exclude_device: Optional[str] = None,
        entity_type: Optional[str] = None,
    ) -> int:
        """Broadcast event to all or filtered connections.

        Args:
            message: Event message
            exclude_device: Optional device ID to exclude
            entity_type: Optional filter by entity type subscription

        Returns:
            Number of connections sent to
        """
        sent_count = 0

        for connection in list(self.connections.values()):
            # Skip excluded device
            if exclude_device and connection.device_id == exclude_device:
                continue

            # Check entity type subscription
            if entity_type and entity_type not in connection.subscriptions:
                continue

            try:
                await connection.websocket.send_json(message.model_dump())
                sent_count += 1
            except Exception as e:
                logger.error(
                    "broadcast_failed",
                    connection_id=connection.connection_id,
                    error=str(e),
                )
                await self.disconnect(connection.connection_id)

        logger.debug(
            "event_broadcasted",
            event_name=message.event_name,
            sent_count=sent_count,
        )

        return sent_count

    async def _heartbeat_loop(self) -> None:
        """Background task to send heartbeat pings."""
        while True:
            try:
                await asyncio.sleep(self.heartbeat_interval)

                ping_message = EventMessage(
                    type="ping",
                    event_name="heartbeat",
                    device_id="server",
                    data={},
                )

                # Send ping to all connections
                for connection in list(self.connections.values()):
                    try:
                        await connection.websocket.send_json(
                            ping_message.model_dump()
                        )
                    except Exception:
                        await self.disconnect(connection.connection_id)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("heartbeat_loop_error", error=str(e))

    def get_online_devices(self) -> list[str]:
        """Get list of currently online device IDs.

        Returns:
            List of device IDs
        """
        return list(self.device_connections.keys())

    def get_connection_count(self) -> int:
        """Get total active connection count.

        Returns:
            Number of active connections
        """
        return len(self.connections)
