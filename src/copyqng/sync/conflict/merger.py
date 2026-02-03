"""Three-way merge algorithm for conflict detection and resolution.

This module implements a three-way merge algorithm that compares:
- Base: Last known synced version
- Local: Current local version
- Server: Current server version

By comparing all three, we can distinguish between:
1. Sequential updates (no conflict)
2. True conflicts (concurrent edits)
"""

from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, Optional, Union

from copyqng.storage.models import ClipboardItem, Tab
from copyqng.sync.conflict.vector_clock import VectorClock
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class ConflictType(Enum):
    """Type of conflict detected."""

    NO_CONFLICT = "no_conflict"
    LOCAL_MODIFIED = "local_modified"
    SERVER_MODIFIED = "server_modified"
    BOTH_MODIFIED = "both_modified"
    DELETE_UPDATE = "delete_update"
    BOTH_DELETED = "both_deleted"


@dataclass
class MergeResult:
    """Result of a three-way merge operation.

    Attributes:
        has_conflict: Whether a conflict was detected
        conflict_type: Type of conflict (if any)
        resolved_version: The resolved entity (if no conflict or auto-resolved)
        base_version: The base version (for reference)
        local_version: The local version (for reference)
        server_version: The server version (for reference)
        resolution_strategy: How the conflict was resolved (if applicable)
        conflict_details: Human-readable description of the conflict
    """

    has_conflict: bool
    conflict_type: ConflictType
    resolved_version: Optional[Union[Tab, ClipboardItem, Dict[str, Any]]]
    base_version: Optional[Union[Tab, ClipboardItem, Dict[str, Any]]]
    local_version: Optional[Union[Tab, ClipboardItem, Dict[str, Any]]]
    server_version: Optional[Union[Tab, ClipboardItem, Dict[str, Any]]]
    resolution_strategy: Optional[str] = None
    conflict_details: Optional[str] = None


class ThreeWayMerger:
    """Three-way merge algorithm for distributed synchronization.

    This merger compares base, local, and server versions to detect
    conflicts and automatically resolve when possible.

    The algorithm:
    1. If base == local == server: No changes, no conflict
    2. If base == local, server changed: Use server version
    3. If base == server, local changed: Use local version
    4. If local == server: No conflict (both made same change)
    5. If all three different: Check vector clocks for ordering
    6. If vector clocks concurrent: True conflict

    Example:
        >>> merger = ThreeWayMerger()
        >>> result = merger.merge(base_item, local_item, server_item)
        >>> if result.has_conflict:
        ...     # Handle conflict
        ...     pass
    """

    def __init__(self):
        """Initialize three-way merger."""
        logger.debug("three_way_merger_initialized")

    def merge(
        self,
        base: Optional[Union[Tab, ClipboardItem, Dict[str, Any]]],
        local: Optional[Union[Tab, ClipboardItem, Dict[str, Any]]],
        server: Optional[Union[Tab, ClipboardItem, Dict[str, Any]]],
    ) -> MergeResult:
        """Perform three-way merge.

        Args:
            base: Last known synced version (None if new)
            local: Current local version (None if deleted locally)
            server: Current server version (None if deleted on server)

        Returns:
            MergeResult with conflict detection and resolution

        Example:
            >>> # No conflict - server-only change
            >>> result = merger.merge(base, base, server)
            >>> assert not result.has_conflict
            >>> assert result.resolved_version == server

            >>> # Conflict - both changed
            >>> result = merger.merge(base, local, server)
            >>> assert result.has_conflict
        """
        logger.debug(
            "three_way_merge_started",
            has_base=base is not None,
            has_local=local is not None,
            has_server=server is not None,
        )

        # Case 1: All three are None (shouldn't happen)
        if base is None and local is None and server is None:
            logger.warning("three_way_merge_all_none")
            return MergeResult(
                has_conflict=False,
                conflict_type=ConflictType.NO_CONFLICT,
                resolved_version=None,
                base_version=None,
                local_version=None,
                server_version=None,
                conflict_details="All versions are None",
            )

        # Case 2: Both deleted (no conflict)
        if local is None and server is None:
            logger.debug("three_way_merge_both_deleted")
            return MergeResult(
                has_conflict=False,
                conflict_type=ConflictType.BOTH_DELETED,
                resolved_version=None,
                base_version=base,
                local_version=None,
                server_version=None,
                conflict_details="Both local and server deleted the item",
            )

        # Case 3: Delete-update conflict (local deleted, server updated)
        if local is None and server is not None:
            if not self._equals(base, server):
                logger.warning("delete_update_conflict_local_deleted")
                return MergeResult(
                    has_conflict=True,
                    conflict_type=ConflictType.DELETE_UPDATE,
                    resolved_version=None,
                    base_version=base,
                    local_version=None,
                    server_version=server,
                    conflict_details="Local deleted but server updated",
                )
            else:
                # Base == server, local deleted - use local (deleted)
                return MergeResult(
                    has_conflict=False,
                    conflict_type=ConflictType.LOCAL_MODIFIED,
                    resolved_version=None,
                    base_version=base,
                    local_version=None,
                    server_version=server,
                    conflict_details="Local deleted, server unchanged",
                )

        # Case 4: Delete-update conflict (server deleted, local updated)
        if server is None and local is not None:
            if not self._equals(base, local):
                logger.warning("delete_update_conflict_server_deleted")
                return MergeResult(
                    has_conflict=True,
                    conflict_type=ConflictType.DELETE_UPDATE,
                    resolved_version=None,
                    base_version=base,
                    local_version=local,
                    server_version=None,
                    conflict_details="Server deleted but local updated",
                )
            else:
                # Base == local, server deleted - use server (deleted)
                return MergeResult(
                    has_conflict=False,
                    conflict_type=ConflictType.SERVER_MODIFIED,
                    resolved_version=None,
                    base_version=base,
                    local_version=local,
                    server_version=None,
                    conflict_details="Server deleted, local unchanged",
                )

        # From here on, both local and server exist

        # Case 5: No base (new item on both sides)
        if base is None:
            if self._equals(local, server):
                # Same item created on both sides (unlikely but possible)
                return MergeResult(
                    has_conflict=False,
                    conflict_type=ConflictType.NO_CONFLICT,
                    resolved_version=local,
                    base_version=None,
                    local_version=local,
                    server_version=server,
                    conflict_details="Same item created on both sides",
                )
            else:
                # Different items with same ID created (conflict)
                logger.warning("conflict_new_item_both_sides")
                return MergeResult(
                    has_conflict=True,
                    conflict_type=ConflictType.BOTH_MODIFIED,
                    resolved_version=None,
                    base_version=None,
                    local_version=local,
                    server_version=server,
                    conflict_details="Different items created with same ID",
                )

        # Case 6: Base == local == server (no changes)
        if self._equals(base, local) and self._equals(base, server):
            logger.debug("three_way_merge_no_changes")
            return MergeResult(
                has_conflict=False,
                conflict_type=ConflictType.NO_CONFLICT,
                resolved_version=local,
                base_version=base,
                local_version=local,
                server_version=server,
                conflict_details="No changes detected",
            )

        # Case 7: Base == local, server changed (use server)
        if self._equals(base, local) and not self._equals(base, server):
            logger.debug("three_way_merge_server_only_change")
            return MergeResult(
                has_conflict=False,
                conflict_type=ConflictType.SERVER_MODIFIED,
                resolved_version=server,
                base_version=base,
                local_version=local,
                server_version=server,
                conflict_details="Server-only change, accepting server version",
            )

        # Case 8: Base == server, local changed (use local)
        if self._equals(base, server) and not self._equals(base, local):
            logger.debug("three_way_merge_local_only_change")
            return MergeResult(
                has_conflict=False,
                conflict_type=ConflictType.LOCAL_MODIFIED,
                resolved_version=local,
                base_version=base,
                local_version=local,
                server_version=server,
                conflict_details="Local-only change, keeping local version",
            )

        # Case 9: Local == server (both made same change)
        if self._equals(local, server):
            logger.debug("three_way_merge_same_change")
            return MergeResult(
                has_conflict=False,
                conflict_type=ConflictType.NO_CONFLICT,
                resolved_version=local,
                base_version=base,
                local_version=local,
                server_version=server,
                conflict_details="Both sides made identical changes",
            )

        # Case 10: All three different - check vector clocks
        local_clock = self._get_vector_clock(local)
        server_clock = self._get_vector_clock(server)

        if local_clock and server_clock:
            if local_clock.happens_before(server_clock):
                # Local happened before server - use server
                logger.debug("three_way_merge_local_before_server")
                return MergeResult(
                    has_conflict=False,
                    conflict_type=ConflictType.SERVER_MODIFIED,
                    resolved_version=server,
                    base_version=base,
                    local_version=local,
                    server_version=server,
                    conflict_details="Local changes superseded by server (vector clock ordering)",
                )
            elif server_clock.happens_before(local_clock):
                # Server happened before local - use local
                logger.debug("three_way_merge_server_before_local")
                return MergeResult(
                    has_conflict=False,
                    conflict_type=ConflictType.LOCAL_MODIFIED,
                    resolved_version=local,
                    base_version=base,
                    local_version=local,
                    server_version=server,
                    conflict_details="Server changes superseded by local (vector clock ordering)",
                )
            else:
                # Concurrent - true conflict
                logger.warning("three_way_merge_concurrent_conflict")
                return MergeResult(
                    has_conflict=True,
                    conflict_type=ConflictType.BOTH_MODIFIED,
                    resolved_version=None,
                    base_version=base,
                    local_version=local,
                    server_version=server,
                    conflict_details="Concurrent modifications detected (both sides changed)",
                )
        else:
            # No vector clocks available - assume conflict
            logger.warning("three_way_merge_conflict_no_vector_clock")
            return MergeResult(
                has_conflict=True,
                conflict_type=ConflictType.BOTH_MODIFIED,
                resolved_version=None,
                base_version=base,
                local_version=local,
                server_version=server,
                conflict_details="Both sides modified, no vector clock for ordering",
            )

    def _equals(
        self,
        a: Optional[Union[Tab, ClipboardItem, Dict[str, Any]]],
        b: Optional[Union[Tab, ClipboardItem, Dict[str, Any]]],
    ) -> bool:
        """Check if two versions are equal.

        Args:
            a: First version
            b: Second version

        Returns:
            True if versions are equal (ignoring sync metadata)
        """
        # Both None
        if a is None and b is None:
            return True

        # One is None
        if a is None or b is None:
            return False

        # Compare based on type
        if isinstance(a, Tab) and isinstance(b, Tab):
            return self._equals_tab(a, b)
        elif isinstance(a, ClipboardItem) and isinstance(b, ClipboardItem):
            return self._equals_item(a, b)
        elif isinstance(a, dict) and isinstance(b, dict):
            return self._equals_dict(a, b)
        else:
            # Different types
            return False

    def _equals_tab(self, a: Tab, b: Tab) -> bool:
        """Check if two tabs are equal (excluding sync metadata).

        Args:
            a: First tab
            b: Second tab

        Returns:
            True if tabs are equal
        """
        return (
            a.name == b.name
            and a.icon == b.icon
            and a.max_items == b.max_items
            and a.store_items == b.store_items
        )

    def _equals_item(self, a: ClipboardItem, b: ClipboardItem) -> bool:
        """Check if two clipboard items are equal (excluding sync metadata).

        Args:
            a: First item
            b: Second item

        Returns:
            True if items are equal
        """
        return (
            a.content_hash == b.content_hash
            and a.is_pinned == b.is_pinned
            and a.is_favorite == b.is_favorite
            and a.source_app == b.source_app
            and a.source_window_title == b.source_window_title
        )

    def _equals_dict(self, a: Dict[str, Any], b: Dict[str, Any]) -> bool:
        """Check if two dictionaries are equal (excluding sync fields).

        Args:
            a: First dict
            b: Second dict

        Returns:
            True if dicts are equal
        """
        # Fields to exclude from comparison
        sync_fields = {
            "sync_status",
            "sync_version",
            "device_id",
            "vector_clock",
            "local_modified_at",
            "server_synced_at",
            "sync_error",
            "sync_retry_count",
            "is_deleted",
            "deleted_at",
        }

        # Get keys excluding sync fields
        keys_a = set(a.keys()) - sync_fields
        keys_b = set(b.keys()) - sync_fields

        if keys_a != keys_b:
            return False

        # Compare values
        for key in keys_a:
            if a[key] != b[key]:
                return False

        return True

    def _get_vector_clock(
        self, entity: Optional[Union[Tab, ClipboardItem, Dict[str, Any]]]
    ) -> Optional[VectorClock]:
        """Extract vector clock from entity.

        Args:
            entity: Tab, ClipboardItem, or dict

        Returns:
            VectorClock if available, None otherwise
        """
        if entity is None:
            return None

        try:
            if isinstance(entity, (Tab, ClipboardItem)):
                if entity.vector_clock:
                    return VectorClock.from_json(entity.vector_clock)
            elif isinstance(entity, dict):
                if "vector_clock" in entity and entity["vector_clock"]:
                    return VectorClock.from_json(entity["vector_clock"])
        except (ValueError, AttributeError) as e:
            logger.warning("failed_to_parse_vector_clock", error=str(e))

        return None
