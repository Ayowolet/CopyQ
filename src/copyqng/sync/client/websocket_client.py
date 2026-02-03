"""WebSocket client for real-time sync events."""

import asyncio
import json
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Optional

import websockets
from websockets.exceptions import ConnectionClosed

from copyqng.sync.realtime.events import EventMessage
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class WebSocketClient:
    """Client for real-time sync events via WebSocket.

    Features:
    - Automatic reconnection with exponential backoff
    - Event handler registration
    - Heartbeat monitoring
    - Subscription management
    """

    def __init__(
        self,
        server_url: str,
        device_id: str,
        auto_reconnect: bool = True,
        reconnect_delay: int = 5,
        max_reconnect_delay: int = 60,
    ):
        """Initialize WebSocket client.

        Args:
            server_url: WebSocket server URL (ws:// or wss://)
            device_id: Device ID
            auto_reconnect: Enable automatic reconnection
            reconnect_delay: Initial reconnect delay in seconds
            max_reconnect_delay: Maximum reconnect delay
        """
        self.server_url = server_url.rstrip("/")
        self.device_id = device_id
        self.auto_reconnect = auto_reconnect
        self.reconnect_delay = reconnect_delay
        self.max_reconnect_delay = max_reconnect_delay

        self.websocket: Optional[websockets.WebSocketClientProtocol] = None
        self.connected = False
        self._receive_task: Optional[asyncio.Task] = None
        self._heartbeat_task: Optional[asyncio.Task] = None
        self._event_handlers: Dict[str, list[Callable]] = {}

        # Connection state
        self._reconnect_attempts = 0
        self._last_pong: Optional[datetime] = None

        logger.info(
            "websocket_client_initialized",
            server_url=server_url,
            device_id=device_id,
        )

    async def connect(self) -> bool:
        """Connect to WebSocket server.

        Returns:
            True if connected successfully
        """
        try:
            ws_url = f"{self.server_url}/ws/sync/{self.device_id}"

            logger.info("websocket_connecting", url=ws_url)

            self.websocket = await websockets.connect(
                ws_url,
                ping_interval=None,  # We handle our own heartbeat
            )

            self.connected = True
            self._reconnect_attempts = 0
            self._last_pong = datetime.now(timezone.utc)

            # Start receive loop
            self._receive_task = asyncio.create_task(self._receive_loop())

            # Start heartbeat monitor
            self._heartbeat_task = asyncio.create_task(self._heartbeat_monitor())

            logger.info("websocket_connected")

            # Trigger connected event
            await self._trigger_event("connected", {})

            return True

        except Exception as e:
            logger.error("websocket_connection_failed", error=str(e))
            self.connected = False

            # Auto reconnect
            if self.auto_reconnect:
                asyncio.create_task(self._reconnect())

            return False

    async def disconnect(self) -> None:
        """Disconnect from WebSocket server."""
        self.connected = False
        self.auto_reconnect = False  # Prevent reconnection

        # Cancel tasks
        if self._receive_task:
            self._receive_task.cancel()
        if self._heartbeat_task:
            self._heartbeat_task.cancel()

        # Close websocket
        if self.websocket:
            await self.websocket.close()

        logger.info("websocket_disconnected")

    async def _receive_loop(self) -> None:
        """Receive and process messages from server."""
        while self.connected and self.websocket:
            try:
                raw_message = await self.websocket.recv()

                # Parse message
                data = json.loads(raw_message)
                message = EventMessage(**data)

                # Handle different message types
                if message.type == "ping":
                    # Respond with pong
                    pong = EventMessage(
                        type="pong",
                        event_name="heartbeat",
                        device_id=self.device_id,
                        data={},
                    )
                    await self.websocket.send(pong.model_dump_json())
                    self._last_pong = datetime.now(timezone.utc)

                elif message.type == "system":
                    logger.debug("system_message", event=message.event_name)

                elif message.type in ["event", "presence"]:
                    # Trigger registered handlers
                    await self._trigger_event(message.event_name, message.data)

                else:
                    logger.warning("unknown_message_type", type=message.type)

            except ConnectionClosed:
                logger.warning("websocket_connection_closed")
                self.connected = False

                if self.auto_reconnect:
                    asyncio.create_task(self._reconnect())

                break

            except Exception as e:
                logger.error("receive_error", error=str(e))

    async def _reconnect(self) -> None:
        """Attempt to reconnect with exponential backoff."""
        delay = min(
            self.reconnect_delay * (2 ** self._reconnect_attempts),
            self.max_reconnect_delay,
        )

        logger.info(
            "websocket_reconnecting",
            attempt=self._reconnect_attempts + 1,
            delay_seconds=delay,
        )

        await asyncio.sleep(delay)

        self._reconnect_attempts += 1
        success = await self.connect()

        if not success and self.auto_reconnect:
            asyncio.create_task(self._reconnect())

    async def _heartbeat_monitor(self) -> None:
        """Monitor connection health via heartbeat."""
        while self.connected:
            try:
                await asyncio.sleep(60)  # Check every minute

                # Check if we've received pong recently
                if self._last_pong:
                    elapsed = (datetime.now(timezone.utc) - self._last_pong).seconds
                    if elapsed > 90:  # No pong in 90 seconds
                        logger.warning("heartbeat_timeout", elapsed_seconds=elapsed)
                        self.connected = False

                        if self.auto_reconnect:
                            asyncio.create_task(self._reconnect())

                        break

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("heartbeat_monitor_error", error=str(e))

    def on(self, event_name: str, handler: Callable[[Dict[str, Any]], None]) -> None:
        """Register event handler.

        Args:
            event_name: Event name to listen for
            handler: Async or sync callback function
        """
        if event_name not in self._event_handlers:
            self._event_handlers[event_name] = []

        self._event_handlers[event_name].append(handler)

        logger.debug("event_handler_registered", event_type=event_name)

    def off(self, event_name: str, handler: Optional[Callable] = None) -> None:
        """Unregister event handler.

        Args:
            event_name: Event name
            handler: Specific handler to remove (or all if None)
        """
        if event_name not in self._event_handlers:
            return

        if handler is None:
            del self._event_handlers[event_name]
        else:
            self._event_handlers[event_name] = [
                h for h in self._event_handlers[event_name] if h != handler
            ]

    async def _trigger_event(self, event_name: str, data: Dict[str, Any]) -> None:
        """Trigger registered event handlers.

        Args:
            event_name: Event name
            data: Event data
        """
        handlers = self._event_handlers.get(event_name, [])

        for handler in handlers:
            try:
                if asyncio.iscoroutinefunction(handler):
                    await handler(data)
                else:
                    handler(data)
            except Exception as e:
                logger.error(
                    "event_handler_error",
                    event=event_name,
                    error=str(e),
                    exc_info=True,
                )

    async def subscribe(self, entity_type: str) -> None:
        """Subscribe to entity type events.

        Args:
            entity_type: Entity type (tab, clipboard_item)
        """
        if not self.connected or not self.websocket:
            logger.warning("cannot_subscribe_not_connected")
            return

        message = EventMessage(
            type="subscribe",
            event_name="subscribe",
            device_id=self.device_id,
            data={"entity_type": entity_type},
        )

        await self.websocket.send(message.model_dump_json())
        logger.debug("subscribed", entity_type=entity_type)

    async def unsubscribe(self, entity_type: str) -> None:
        """Unsubscribe from entity type events.

        Args:
            entity_type: Entity type
        """
        if not self.connected or not self.websocket:
            return

        message = EventMessage(
            type="unsubscribe",
            event_name="unsubscribe",
            device_id=self.device_id,
            data={"entity_type": entity_type},
        )

        await self.websocket.send(message.model_dump_json())
        logger.debug("unsubscribed", entity_type=entity_type)
