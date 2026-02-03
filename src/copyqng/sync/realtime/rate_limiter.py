"""Rate limiting for WebSocket connections."""

from datetime import datetime, timezone
from typing import Dict

from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class WebSocketRateLimiter:
    """Rate limiter for WebSocket messages.

    Features:
    - Message count rate limiting (messages per minute)
    - Byte size rate limiting (bytes per minute)
    - Per-connection tracking
    - Sliding window implementation
    """

    def __init__(
        self,
        max_messages_per_minute: int = 60,
        max_bytes_per_minute: int = 102400,  # 100KB
        window_seconds: int = 60,
    ):
        """Initialize rate limiter.

        Args:
            max_messages_per_minute: Maximum messages allowed per minute
            max_bytes_per_minute: Maximum bytes allowed per minute
            window_seconds: Sliding window size in seconds
        """
        self.max_messages_per_minute = max_messages_per_minute
        self.max_bytes_per_minute = max_bytes_per_minute
        self.window_seconds = window_seconds

        # connection_id -> {'messages': [(timestamp, size), ...], 'total_bytes': int}
        self.connection_data: Dict[str, dict] = {}

        logger.info(
            "websocket_rate_limiter_initialized",
            max_messages=max_messages_per_minute,
            max_bytes=max_bytes_per_minute,
        )

    def check_rate_limit(
        self, connection_id: str, message_size: int = 0
    ) -> tuple[bool, str]:
        """Check if message should be allowed.

        Args:
            connection_id: Connection identifier
            message_size: Size of message in bytes

        Returns:
            (allowed, reason) - True if allowed, False with reason if blocked
        """
        now = datetime.now(timezone.utc)

        # Initialize connection data if new
        if connection_id not in self.connection_data:
            self.connection_data[connection_id] = {
                "messages": [],
                "total_bytes": 0,
            }

        data = self.connection_data[connection_id]

        # Clean old messages outside window
        cutoff_time = now.timestamp() - self.window_seconds
        data["messages"] = [
            (ts, size) for ts, size in data["messages"] if ts > cutoff_time
        ]

        # Recalculate total bytes
        data["total_bytes"] = sum(size for _, size in data["messages"])

        # Check message count
        message_count = len(data["messages"])
        if message_count >= self.max_messages_per_minute:
            logger.warning(
                "rate_limit_exceeded_messages",
                connection_id=connection_id,
                message_count=message_count,
                limit=self.max_messages_per_minute,
            )
            return False, f"Message rate limit exceeded ({message_count}/{self.max_messages_per_minute})"

        # Check byte count
        if data["total_bytes"] + message_size > self.max_bytes_per_minute:
            logger.warning(
                "rate_limit_exceeded_bytes",
                connection_id=connection_id,
                total_bytes=data["total_bytes"] + message_size,
                limit=self.max_bytes_per_minute,
            )
            return (
                False,
                f"Byte rate limit exceeded ({data['total_bytes']}/{self.max_bytes_per_minute})",
            )

        # Record this message
        data["messages"].append((now.timestamp(), message_size))
        data["total_bytes"] += message_size

        return True, ""

    def remove_connection(self, connection_id: str) -> None:
        """Remove rate limit data for a connection.

        Args:
            connection_id: Connection identifier
        """
        if connection_id in self.connection_data:
            del self.connection_data[connection_id]

    def get_connection_stats(self, connection_id: str) -> dict:
        """Get rate limit stats for a connection.

        Args:
            connection_id: Connection identifier

        Returns:
            Stats dictionary with message count and byte count
        """
        if connection_id not in self.connection_data:
            return {
                "message_count": 0,
                "total_bytes": 0,
                "max_messages": self.max_messages_per_minute,
                "max_bytes": self.max_bytes_per_minute,
            }

        data = self.connection_data[connection_id]

        # Clean old messages
        now = datetime.now(timezone.utc)
        cutoff_time = now.timestamp() - self.window_seconds
        active_messages = [
            (ts, size) for ts, size in data["messages"] if ts > cutoff_time
        ]

        return {
            "message_count": len(active_messages),
            "total_bytes": sum(size for _, size in active_messages),
            "max_messages": self.max_messages_per_minute,
            "max_bytes": self.max_bytes_per_minute,
        }

    def cleanup_old_connections(self, older_than_seconds: int = 3600) -> int:
        """Clean up rate limit data for old connections.

        Args:
            older_than_seconds: Remove connections inactive for this many seconds

        Returns:
            Number of connections removed
        """
        now = datetime.now(timezone.utc)
        cutoff_time = now.timestamp() - older_than_seconds
        to_remove = []

        for connection_id, data in self.connection_data.items():
            if data["messages"]:
                last_message_time = max(ts for ts, _ in data["messages"])
                if last_message_time < cutoff_time:
                    to_remove.append(connection_id)
            else:
                # No messages recorded, remove
                to_remove.append(connection_id)

        for connection_id in to_remove:
            del self.connection_data[connection_id]

        if to_remove:
            logger.info("rate_limiter_cleanup", removed=len(to_remove))

        return len(to_remove)
