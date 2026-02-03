"""Vector clock implementation for distributed conflict detection.

Vector clocks provide a partial ordering of events in a distributed system,
allowing us to determine:
1. Whether one event happened before another
2. Whether two events are concurrent (potential conflict)

This is more accurate than using timestamps, which can be affected by clock skew.
"""

import json
from typing import Dict, Optional

from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class VectorClock:
    """Vector clock for distributed synchronization.

    A vector clock is a dictionary mapping device IDs to version numbers.
    Each device increments its own counter when making changes.

    Example:
        >>> clock = VectorClock.from_dict({"device_a": 1, "device_b": 0})
        >>> clock.increment("device_a")
        >>> clock.to_dict()
        {"device_a": 2, "device_b": 0}

    Properties:
        - If clock_a < clock_b, then clock_a happened before clock_b
        - If clock_a > clock_b, then clock_b happened before clock_a
        - If neither, they are concurrent (conflict)
    """

    def __init__(self, clock: Optional[Dict[str, int]] = None):
        """Initialize vector clock.

        Args:
            clock: Initial clock state (device_id -> version)
        """
        self._clock: Dict[str, int] = clock.copy() if clock else {}

        logger.debug("vector_clock_initialized", clock=self._clock)

    @classmethod
    def from_json(cls, json_str: str) -> "VectorClock":
        """Create vector clock from JSON string.

        Args:
            json_str: JSON-encoded clock

        Returns:
            VectorClock instance

        Example:
            >>> clock = VectorClock.from_json('{"device_a": 1}')
        """
        if not json_str:
            return cls()

        try:
            clock_dict = json.loads(json_str)
            return cls(clock_dict)
        except json.JSONDecodeError as e:
            logger.error("vector_clock_parse_error", json_str=json_str, error=str(e))
            raise ValueError(f"Invalid vector clock JSON: {e}")

    @classmethod
    def from_dict(cls, clock_dict: Dict[str, int]) -> "VectorClock":
        """Create vector clock from dictionary.

        Args:
            clock_dict: Dictionary mapping device IDs to versions

        Returns:
            VectorClock instance

        Example:
            >>> clock = VectorClock.from_dict({"device_a": 1, "device_b": 2})
        """
        return cls(clock_dict)

    def to_json(self) -> str:
        """Serialize clock to JSON string.

        Returns:
            JSON-encoded clock

        Example:
            >>> clock = VectorClock({"device_a": 1})
            >>> clock.to_json()
            '{"device_a": 1}'
        """
        return json.dumps(self._clock, sort_keys=True)

    def to_dict(self) -> Dict[str, int]:
        """Convert clock to dictionary.

        Returns:
            Dictionary mapping device IDs to versions

        Example:
            >>> clock = VectorClock({"device_a": 1})
            >>> clock.to_dict()
            {"device_a": 1}
        """
        return self._clock.copy()

    def increment(self, device_id: str) -> None:
        """Increment version for a device.

        Args:
            device_id: Device identifier

        Example:
            >>> clock = VectorClock()
            >>> clock.increment("device_a")
            >>> clock.get_version("device_a")
            1
        """
        current = self._clock.get(device_id, 0)
        self._clock[device_id] = current + 1

        logger.debug(
            "vector_clock_incremented",
            device_id=device_id,
            new_version=self._clock[device_id],
        )

    def update(self, other: "VectorClock") -> None:
        """Update this clock by merging with another clock.

        For each device, take the maximum version between the two clocks.
        This is called when receiving updates from other devices.

        Args:
            other: Another vector clock

        Example:
            >>> clock_a = VectorClock({"device_a": 2, "device_b": 1})
            >>> clock_b = VectorClock({"device_a": 1, "device_b": 3})
            >>> clock_a.update(clock_b)
            >>> clock_a.to_dict()
            {"device_a": 2, "device_b": 3}
        """
        for device_id, version in other._clock.items():
            current = self._clock.get(device_id, 0)
            self._clock[device_id] = max(current, version)

        logger.debug("vector_clock_updated", clock=self._clock)

    def get_version(self, device_id: str) -> int:
        """Get version for a specific device.

        Args:
            device_id: Device identifier

        Returns:
            Version number (0 if device not in clock)

        Example:
            >>> clock = VectorClock({"device_a": 5})
            >>> clock.get_version("device_a")
            5
            >>> clock.get_version("device_b")
            0
        """
        return self._clock.get(device_id, 0)

    def happens_before(self, other: "VectorClock") -> bool:
        """Check if this clock happens before another clock.

        Clock A happens before clock B if:
        - For all devices, A[device] <= B[device]
        - For at least one device, A[device] < B[device]

        Args:
            other: Another vector clock

        Returns:
            True if this clock happened before the other

        Example:
            >>> clock_a = VectorClock({"device_a": 1, "device_b": 2})
            >>> clock_b = VectorClock({"device_a": 2, "device_b": 2})
            >>> clock_a.happens_before(clock_b)
            True
            >>> clock_b.happens_before(clock_a)
            False
        """
        # Get all device IDs from both clocks
        all_devices = set(self._clock.keys()) | set(other._clock.keys())

        less_or_equal = True
        strictly_less = False

        for device_id in all_devices:
            self_version = self.get_version(device_id)
            other_version = other.get_version(device_id)

            if self_version > other_version:
                # If any component is greater, we don't happen before
                less_or_equal = False
                break

            if self_version < other_version:
                strictly_less = True

        result = less_or_equal and strictly_less

        logger.debug(
            "vector_clock_happens_before",
            self_clock=self._clock,
            other_clock=other._clock,
            result=result,
        )

        return result

    def is_concurrent(self, other: "VectorClock") -> bool:
        """Check if this clock is concurrent with another clock.

        Two clocks are concurrent if neither happens before the other.
        This indicates a conflict that needs resolution.

        Args:
            other: Another vector clock

        Returns:
            True if clocks are concurrent (conflict)

        Example:
            >>> clock_a = VectorClock({"device_a": 2, "device_b": 1})
            >>> clock_b = VectorClock({"device_a": 1, "device_b": 2})
            >>> clock_a.is_concurrent(clock_b)
            True
        """
        concurrent = not self.happens_before(other) and not other.happens_before(self)

        if concurrent:
            logger.warning(
                "vector_clock_concurrent_detected",
                self_clock=self._clock,
                other_clock=other._clock,
            )

        return concurrent

    def __eq__(self, other: object) -> bool:
        """Check if two clocks are equal.

        Args:
            other: Another object

        Returns:
            True if clocks are equal
        """
        if not isinstance(other, VectorClock):
            return False

        # Get all device IDs
        all_devices = set(self._clock.keys()) | set(other._clock.keys())

        # Compare all versions
        for device_id in all_devices:
            if self.get_version(device_id) != other.get_version(device_id):
                return False

        return True

    def __lt__(self, other: "VectorClock") -> bool:
        """Check if this clock is less than another (happens before).

        Args:
            other: Another vector clock

        Returns:
            True if this clock happens before the other
        """
        return self.happens_before(other)

    def __le__(self, other: "VectorClock") -> bool:
        """Check if this clock is less than or equal to another.

        Args:
            other: Another vector clock

        Returns:
            True if this clock happens before or equals the other
        """
        return self.happens_before(other) or self == other

    def __gt__(self, other: "VectorClock") -> bool:
        """Check if this clock is greater than another.

        Args:
            other: Another vector clock

        Returns:
            True if the other clock happens before this one
        """
        return other.happens_before(self)

    def __ge__(self, other: "VectorClock") -> bool:
        """Check if this clock is greater than or equal to another.

        Args:
            other: Another vector clock

        Returns:
            True if the other clock happens before or equals this one
        """
        return other.happens_before(self) or self == other

    def __repr__(self) -> str:
        """String representation of clock.

        Returns:
            String representation
        """
        return f"VectorClock({self._clock})"

    def __str__(self) -> str:
        """Human-readable string representation.

        Returns:
            String representation
        """
        return self.to_json()
