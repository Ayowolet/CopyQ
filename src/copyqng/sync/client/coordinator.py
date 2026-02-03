"""Sync coordinator integrating REST and WebSocket."""

from typing import Optional

from copyqng.sync.client.client import SyncClient
from copyqng.sync.client.websocket_client import WebSocketClient
from copyqng.sync.queue.manager import SyncPriority, SyncQueueManager
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class SyncCoordinator:
    """Coordinates REST sync and WebSocket events.

    Responsibilities:
    - Listen to WebSocket events
    - Trigger REST pull when remote changes detected
    - Emit local events after REST push
    - Manage sync queue based on events
    """

    def __init__(
        self,
        rest_client: SyncClient,
        ws_client: WebSocketClient,
        queue_manager: SyncQueueManager,
    ):
        """Initialize sync coordinator.

        Args:
            rest_client: REST sync client
            ws_client: WebSocket client
            queue_manager: Sync queue manager
        """
        self.rest_client = rest_client
        self.ws_client = ws_client
        self.queue_manager = queue_manager

        # Register event handlers
        self._register_handlers()

        logger.info("sync_coordinator_initialized")

    def _register_handlers(self) -> None:
        """Register WebSocket event handlers."""
        # Sync events
        self.ws_client.on("sync_completed", self._on_sync_completed)
        self.ws_client.on("item_created", self._on_item_created)
        self.ws_client.on("item_updated", self._on_item_updated)
        self.ws_client.on("item_deleted", self._on_item_deleted)

        # Presence events
        self.ws_client.on("device_connected", self._on_device_connected)
        self.ws_client.on("device_disconnected", self._on_device_disconnected)

        # Conflict events
        self.ws_client.on("conflict_detected", self._on_conflict_detected)

    async def _on_sync_completed(self, data: dict) -> None:
        """Handle sync_completed event from another device.

        Triggers a pull to get the new data.
        """
        entity_type = data.get("entity_type")
        entity_id = data.get("entity_id")

        logger.info(
            "remote_sync_detected",
            entity_type=entity_type,
            entity_id=entity_id,
        )

        # Queue a high-priority pull
        self.queue_manager.enqueue(
            entity_type=entity_type,
            entity_id=entity_id,
            operation="pull",
            priority=SyncPriority.HIGH,
        )

    async def _on_item_created(self, data: dict) -> None:
        """Handle item_created event."""
        logger.debug("item_created_event", data=data)
        await self._on_sync_completed(data)

    async def _on_item_updated(self, data: dict) -> None:
        """Handle item_updated event."""
        logger.debug("item_updated_event", data=data)
        await self._on_sync_completed(data)

    async def _on_item_deleted(self, data: dict) -> None:
        """Handle item_deleted event."""
        logger.debug("item_deleted_event", data=data)
        await self._on_sync_completed(data)

    async def _on_device_connected(self, data: dict) -> None:
        """Handle device_connected event."""
        device_id = data.get("device_id")
        logger.info("device_connected", device_id=device_id)

    async def _on_device_disconnected(self, data: dict) -> None:
        """Handle device_disconnected event."""
        device_id = data.get("device_id")
        logger.info("device_disconnected", device_id=device_id)

    async def _on_conflict_detected(self, data: dict) -> None:
        """Handle conflict_detected event."""
        logger.warning("conflict_detected", data=data)

    async def start(self) -> None:
        """Start coordinator (connect WebSocket)."""
        await self.ws_client.connect()

        # Subscribe to relevant entity types
        await self.ws_client.subscribe("clipboard_item")
        await self.ws_client.subscribe("tab")

        logger.info("sync_coordinator_started")

    async def stop(self) -> None:
        """Stop coordinator (disconnect WebSocket)."""
        await self.ws_client.disconnect()
        logger.info("sync_coordinator_stopped")
