"""Presence tracking for connected devices."""

from datetime import datetime, timezone
from typing import Dict, Optional

from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class PresenceTracker:
    """Track online/offline status of devices.

    Features:
    - Track device connection state
    - Query online devices
    - Update last_seen timestamps
    - Connection count tracking
    """

    def __init__(self):
        """Initialize presence tracker."""
        self.presence: Dict[str, dict] = {}
        logger.info("presence_tracker_initialized")

    def device_connected(self, device_id: str, connection_id: str) -> None:
        """Mark device as connected.

        Args:
            device_id: Device identifier
            connection_id: Connection identifier
        """
        now = datetime.now(timezone.utc)

        if device_id not in self.presence:
            # First connection for this device
            self.presence[device_id] = {
                "device_id": device_id,
                "status": "online",
                "connection_ids": {connection_id},
                "connection_count": 1,
                "connected_at": now,
                "last_seen_at": now,
            }
            logger.info(
                "device_connected",
                device_id=device_id,
                connection_id=connection_id,
            )
        else:
            # Additional connection for existing device
            self.presence[device_id]["connection_ids"].add(connection_id)
            self.presence[device_id]["connection_count"] = len(
                self.presence[device_id]["connection_ids"]
            )
            self.presence[device_id]["last_seen_at"] = now
            self.presence[device_id]["status"] = "online"

            logger.debug(
                "device_additional_connection",
                device_id=device_id,
                connection_id=connection_id,
                total_connections=self.presence[device_id]["connection_count"],
            )

    def device_disconnected(self, device_id: str, connection_id: str) -> bool:
        """Mark device connection as disconnected.

        Args:
            device_id: Device identifier
            connection_id: Connection identifier

        Returns:
            True if device is now fully offline (no more connections)
        """
        if device_id not in self.presence:
            logger.warning(
                "device_disconnect_unknown",
                device_id=device_id,
                connection_id=connection_id,
            )
            return False

        # Remove this connection
        self.presence[device_id]["connection_ids"].discard(connection_id)
        self.presence[device_id]["connection_count"] = len(
            self.presence[device_id]["connection_ids"]
        )
        self.presence[device_id]["last_seen_at"] = datetime.now(timezone.utc)

        # Check if device is now offline
        if self.presence[device_id]["connection_count"] == 0:
            self.presence[device_id]["status"] = "offline"
            logger.info(
                "device_disconnected",
                device_id=device_id,
                connection_id=connection_id,
            )
            return True
        else:
            logger.debug(
                "device_connection_closed",
                device_id=device_id,
                connection_id=connection_id,
                remaining_connections=self.presence[device_id]["connection_count"],
            )
            return False

    def update_last_seen(self, device_id: str) -> None:
        """Update last seen timestamp for device.

        Args:
            device_id: Device identifier
        """
        if device_id in self.presence:
            self.presence[device_id]["last_seen_at"] = datetime.now(timezone.utc)

    def is_online(self, device_id: str) -> bool:
        """Check if device is online.

        Args:
            device_id: Device identifier

        Returns:
            True if device is online
        """
        if device_id not in self.presence:
            return False

        return self.presence[device_id]["status"] == "online"

    def get_online_devices(self) -> list[str]:
        """Get list of online device IDs.

        Returns:
            List of online device IDs
        """
        return [
            device_id
            for device_id, info in self.presence.items()
            if info["status"] == "online"
        ]

    def get_device_status(self, device_id: str) -> Optional[dict]:
        """Get presence status for a device.

        Args:
            device_id: Device identifier

        Returns:
            Device presence info or None if not found
        """
        return self.presence.get(device_id)

    def get_all_presence(self) -> Dict[str, dict]:
        """Get presence info for all devices.

        Returns:
            Dictionary of device_id -> presence info
        """
        return dict(self.presence)

    def get_connection_count(self, device_id: str) -> int:
        """Get number of active connections for device.

        Args:
            device_id: Device identifier

        Returns:
            Number of active connections
        """
        if device_id not in self.presence:
            return 0

        return self.presence[device_id]["connection_count"]

    def clear_offline_devices(self, older_than_seconds: int = 3600) -> int:
        """Clear offline devices that haven't been seen recently.

        Args:
            older_than_seconds: Remove devices offline for this many seconds

        Returns:
            Number of devices removed
        """
        now = datetime.now(timezone.utc)
        to_remove = []

        for device_id, info in self.presence.items():
            if info["status"] == "offline":
                elapsed = (now - info["last_seen_at"]).total_seconds()
                if elapsed > older_than_seconds:
                    to_remove.append(device_id)

        for device_id in to_remove:
            del self.presence[device_id]

        if to_remove:
            logger.info("presence_cleanup", removed=len(to_remove))

        return len(to_remove)
