"""WebSocket handlers for real-time sync."""

from typing import Optional

from fastapi import WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from copyqng.sync.realtime.connection_manager import ConnectionManager
from copyqng.sync.realtime.events import EventMessage
from copyqng.sync.realtime.rate_limiter import WebSocketRateLimiter
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


# Global singletons
_connection_manager: Optional[ConnectionManager] = None
_rate_limiter: Optional[WebSocketRateLimiter] = None


def get_connection_manager() -> ConnectionManager:
    """Get global connection manager instance."""
    global _connection_manager
    if _connection_manager is None:
        _connection_manager = ConnectionManager()
    return _connection_manager


def get_rate_limiter() -> WebSocketRateLimiter:
    """Get global rate limiter instance."""
    global _rate_limiter
    if _rate_limiter is None:
        _rate_limiter = WebSocketRateLimiter(
            max_messages_per_minute=60,
            max_bytes_per_minute=102400,  # 100KB
        )
    return _rate_limiter


async def websocket_endpoint(
    websocket: WebSocket,
    device_id: str,
):
    """WebSocket endpoint for real-time sync events.

    Path: /ws/sync/{device_id}

    Args:
        websocket: WebSocket connection
        device_id: Device ID from path parameter
    """
    manager = get_connection_manager()
    connection_id = None

    try:
        # Connect
        connection_id = await manager.connect(websocket, device_id)

        logger.info(
            "websocket_connection_established",
            device_id=device_id,
            connection_id=connection_id,
        )

        # Send welcome message
        welcome = EventMessage(
            type="system",
            event_name="connected",
            device_id="server",
            data={
                "connection_id": connection_id,
                "server_version": "1.0.0",
            },
        )
        await websocket.send_json(welcome.model_dump())

        # Message loop
        rate_limiter = get_rate_limiter()

        while True:
            # Receive message
            data = await websocket.receive_json()

            # Calculate message size (approximate)
            import json
            message_size = len(json.dumps(data))

            # Check rate limit
            allowed, reason = rate_limiter.check_rate_limit(
                connection_id, message_size
            )

            if not allowed:
                # Send rate limit error
                await websocket.send_json({
                    "type": "error",
                    "error": "Rate limit exceeded",
                    "details": reason,
                })
                logger.warning(
                    "rate_limit_blocked",
                    connection_id=connection_id,
                    device_id=device_id,
                    reason=reason,
                )
                continue

            try:
                message = EventMessage(**data)

                # Handle different message types
                if message.type == "pong":
                    # Update last_ping timestamp
                    connection = manager.connections.get(connection_id)
                    if connection:
                        from datetime import datetime, timezone
                        connection.last_ping = datetime.now(timezone.utc)

                elif message.type == "subscribe":
                    # Subscribe to entity type
                    entity_type = message.data.get("entity_type")
                    if entity_type:
                        connection = manager.connections.get(connection_id)
                        if connection:
                            connection.subscriptions.add(entity_type)
                            logger.debug(
                                "subscription_added",
                                device_id=device_id,
                                entity_type=entity_type,
                            )

                elif message.type == "unsubscribe":
                    # Unsubscribe from entity type
                    entity_type = message.data.get("entity_type")
                    if entity_type:
                        connection = manager.connections.get(connection_id)
                        if connection:
                            connection.subscriptions.discard(entity_type)
                            logger.debug(
                                "subscription_removed",
                                device_id=device_id,
                                entity_type=entity_type,
                            )

                else:
                    logger.warning(
                        "unknown_message_type",
                        message_type=message.type,
                        device_id=device_id,
                    )

            except ValidationError as e:
                logger.warning(
                    "invalid_message_format",
                    device_id=device_id,
                    error=str(e),
                )
                await websocket.send_json({
                    "type": "error",
                    "error": "Invalid message format",
                })

    except WebSocketDisconnect:
        logger.info("websocket_disconnected_by_client", device_id=device_id)

    except Exception as e:
        logger.error(
            "websocket_error",
            device_id=device_id,
            error=str(e),
            exc_info=True,
        )

    finally:
        # Cleanup
        if connection_id:
            await manager.disconnect(connection_id)
            # Clean up rate limiter data
            rate_limiter.remove_connection(connection_id)
