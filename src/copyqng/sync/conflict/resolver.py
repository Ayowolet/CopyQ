"""Conflict resolution strategies for synchronization conflicts.

This module provides various strategies for resolving synchronization conflicts:
- Manual: Prompt user to choose
- Local wins: Always keep local version
- Server wins: Always accept server version
- Latest wins: Choose based on modification timestamp
- Merge: Attempt to merge non-conflicting fields
"""

from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, Dict, Optional, Union

from copyqng.storage.models import ClipboardItem, Tab
from copyqng.sync.conflict.merger import ConflictType, MergeResult
from copyqng.sync.conflict.vector_clock import VectorClock
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class ResolutionStrategy(Enum):
    """Conflict resolution strategy."""

    MANUAL = "manual"  # Prompt user
    LOCAL_WINS = "local_wins"  # Always keep local
    SERVER_WINS = "server_wins"  # Always accept server
    LATEST_WINS = "latest_wins"  # Choose newest by timestamp
    MERGE = "merge"  # Attempt to merge fields


@dataclass
class ResolutionResult:
    """Result of conflict resolution.

    Attributes:
        resolved: Whether conflict was resolved
        resolved_version: The resolved entity
        strategy_used: Which strategy was used
        user_input_required: Whether manual user input is needed
        resolution_details: Human-readable description
    """

    resolved: bool
    resolved_version: Optional[Union[Tab, ClipboardItem, Dict[str, Any]]]
    strategy_used: ResolutionStrategy
    user_input_required: bool = False
    resolution_details: Optional[str] = None


class ConflictResolver:
    """Resolves synchronization conflicts using various strategies.

    The resolver takes a MergeResult with a conflict and applies
    the configured resolution strategy.

    Example:
        >>> resolver = ConflictResolver(ResolutionStrategy.LOCAL_WINS)
        >>> result = resolver.resolve(merge_result)
        >>> if result.resolved:
        ...     # Apply resolved version
        ...     apply_update(result.resolved_version)
    """

    def __init__(
        self,
        default_strategy: ResolutionStrategy = ResolutionStrategy.MANUAL,
        manual_resolver: Optional[Callable] = None,
    ):
        """Initialize conflict resolver.

        Args:
            default_strategy: Default resolution strategy to use
            manual_resolver: Optional callback for manual resolution
                           Should accept (base, local, server) and return chosen version
        """
        self.default_strategy = default_strategy
        self.manual_resolver = manual_resolver

        logger.debug("conflict_resolver_initialized", strategy=default_strategy.value)

    def resolve(
        self,
        merge_result: MergeResult,
        strategy: Optional[ResolutionStrategy] = None,
    ) -> ResolutionResult:
        """Resolve a conflict using the specified strategy.

        Args:
            merge_result: The merge result containing the conflict
            strategy: Resolution strategy to use (uses default if None)

        Returns:
            ResolutionResult with the resolved version

        Example:
            >>> result = resolver.resolve(merge_result, ResolutionStrategy.LOCAL_WINS)
            >>> assert result.resolved
        """
        if not merge_result.has_conflict:
            # No conflict - return the resolved version
            logger.debug("no_conflict_to_resolve")
            return ResolutionResult(
                resolved=True,
                resolved_version=merge_result.resolved_version,
                strategy_used=ResolutionStrategy.LOCAL_WINS,  # Arbitrary
                resolution_details="No conflict detected",
            )

        strategy = strategy or self.default_strategy

        logger.info(
            "resolving_conflict",
            conflict_type=merge_result.conflict_type.value,
            strategy=strategy.value,
        )

        # Dispatch to strategy handler
        if strategy == ResolutionStrategy.MANUAL:
            return self._resolve_manual(merge_result)
        elif strategy == ResolutionStrategy.LOCAL_WINS:
            return self._resolve_local_wins(merge_result)
        elif strategy == ResolutionStrategy.SERVER_WINS:
            return self._resolve_server_wins(merge_result)
        elif strategy == ResolutionStrategy.LATEST_WINS:
            return self._resolve_latest_wins(merge_result)
        elif strategy == ResolutionStrategy.MERGE:
            return self._resolve_merge(merge_result)
        else:
            logger.error("unknown_resolution_strategy", strategy=strategy)
            raise ValueError(f"Unknown resolution strategy: {strategy}")

    def _resolve_manual(self, merge_result: MergeResult) -> ResolutionResult:
        """Resolve conflict manually (user chooses).

        Args:
            merge_result: The merge result

        Returns:
            ResolutionResult (may require user input)
        """
        if self.manual_resolver:
            try:
                chosen = self.manual_resolver(
                    merge_result.base_version,
                    merge_result.local_version,
                    merge_result.server_version,
                )

                logger.info("manual_resolution_completed")
                return ResolutionResult(
                    resolved=True,
                    resolved_version=chosen,
                    strategy_used=ResolutionStrategy.MANUAL,
                    resolution_details="User manually chose version",
                )
            except Exception as e:
                logger.error("manual_resolution_failed", error=str(e))
                return ResolutionResult(
                    resolved=False,
                    resolved_version=None,
                    strategy_used=ResolutionStrategy.MANUAL,
                    user_input_required=True,
                    resolution_details=f"Manual resolution failed: {e}",
                )
        else:
            # No manual resolver - require user input
            logger.debug("manual_resolution_required")
            return ResolutionResult(
                resolved=False,
                resolved_version=None,
                strategy_used=ResolutionStrategy.MANUAL,
                user_input_required=True,
                resolution_details="Manual resolution required but no resolver configured",
            )

    def _resolve_local_wins(self, merge_result: MergeResult) -> ResolutionResult:
        """Resolve conflict by keeping local version.

        Args:
            merge_result: The merge result

        Returns:
            ResolutionResult with local version
        """
        logger.info("conflict_resolved_local_wins")

        # Handle delete conflicts
        if merge_result.conflict_type == ConflictType.DELETE_UPDATE:
            if merge_result.local_version is None:
                # Local deleted - keep deletion
                return ResolutionResult(
                    resolved=True,
                    resolved_version=None,
                    strategy_used=ResolutionStrategy.LOCAL_WINS,
                    resolution_details="Local deletion wins",
                )

        return ResolutionResult(
            resolved=True,
            resolved_version=merge_result.local_version,
            strategy_used=ResolutionStrategy.LOCAL_WINS,
            resolution_details="Local version chosen (local wins strategy)",
        )

    def _resolve_server_wins(self, merge_result: MergeResult) -> ResolutionResult:
        """Resolve conflict by accepting server version.

        Args:
            merge_result: The merge result

        Returns:
            ResolutionResult with server version
        """
        logger.info("conflict_resolved_server_wins")

        # Handle delete conflicts
        if merge_result.conflict_type == ConflictType.DELETE_UPDATE:
            if merge_result.server_version is None:
                # Server deleted - accept deletion
                return ResolutionResult(
                    resolved=True,
                    resolved_version=None,
                    strategy_used=ResolutionStrategy.SERVER_WINS,
                    resolution_details="Server deletion wins",
                )

        return ResolutionResult(
            resolved=True,
            resolved_version=merge_result.server_version,
            strategy_used=ResolutionStrategy.SERVER_WINS,
            resolution_details="Server version chosen (server wins strategy)",
        )

    def _resolve_latest_wins(self, merge_result: MergeResult) -> ResolutionResult:
        """Resolve conflict by choosing the version with latest timestamp.

        Args:
            merge_result: The merge result

        Returns:
            ResolutionResult with latest version
        """
        local = merge_result.local_version
        server = merge_result.server_version

        # Handle deletions
        if local is None:
            logger.info("conflict_resolved_server_wins_local_deleted")
            return ResolutionResult(
                resolved=True,
                resolved_version=server,
                strategy_used=ResolutionStrategy.LATEST_WINS,
                resolution_details="Server version chosen (local was deleted)",
            )

        if server is None:
            logger.info("conflict_resolved_local_wins_server_deleted")
            return ResolutionResult(
                resolved=True,
                resolved_version=local,
                strategy_used=ResolutionStrategy.LATEST_WINS,
                resolution_details="Local version chosen (server was deleted)",
            )

        # Compare timestamps
        local_time = self._get_modified_time(local)
        server_time = self._get_modified_time(server)

        if local_time and server_time:
            if local_time >= server_time:
                logger.info("conflict_resolved_local_newer")
                return ResolutionResult(
                    resolved=True,
                    resolved_version=local,
                    strategy_used=ResolutionStrategy.LATEST_WINS,
                    resolution_details=f"Local version is newer ({local_time} >= {server_time})",
                )
            else:
                logger.info("conflict_resolved_server_newer")
                return ResolutionResult(
                    resolved=True,
                    resolved_version=server,
                    strategy_used=ResolutionStrategy.LATEST_WINS,
                    resolution_details=f"Server version is newer ({server_time} > {local_time})",
                )
        else:
            # No timestamps - fall back to local wins
            logger.warning("conflict_resolved_no_timestamps_fallback_local")
            return ResolutionResult(
                resolved=True,
                resolved_version=local,
                strategy_used=ResolutionStrategy.LATEST_WINS,
                resolution_details="No timestamps available, defaulting to local version",
            )

    def _resolve_merge(self, merge_result: MergeResult) -> ResolutionResult:
        """Resolve conflict by attempting to merge non-conflicting fields.

        This strategy tries to keep changes from both sides where possible.

        Args:
            merge_result: The merge result

        Returns:
            ResolutionResult with merged version
        """
        base = merge_result.base_version
        local = merge_result.local_version
        server = merge_result.server_version

        # Handle deletions - can't merge with deleted version
        if local is None or server is None:
            logger.warning("cannot_merge_with_deletion")
            # Fall back to latest wins
            return self._resolve_latest_wins(merge_result)

        # Attempt field-level merge
        try:
            merged = self._merge_fields(base, local, server)

            # Update vector clock to reflect merge
            local_clock = self._get_vector_clock(local)
            server_clock = self._get_vector_clock(server)

            if local_clock and server_clock:
                merged_clock = VectorClock(local_clock.to_dict())
                merged_clock.update(server_clock)
                self._set_vector_clock(merged, merged_clock)

            logger.info("conflict_resolved_merged")
            return ResolutionResult(
                resolved=True,
                resolved_version=merged,
                strategy_used=ResolutionStrategy.MERGE,
                resolution_details="Successfully merged non-conflicting fields",
            )

        except Exception as e:
            logger.error("merge_failed", error=str(e))
            # Fall back to latest wins
            return self._resolve_latest_wins(merge_result)

    def _merge_fields(
        self,
        base: Optional[Union[Tab, ClipboardItem, Dict[str, Any]]],
        local: Union[Tab, ClipboardItem, Dict[str, Any]],
        server: Union[Tab, ClipboardItem, Dict[str, Any]],
    ) -> Union[Tab, ClipboardItem, Dict[str, Any]]:
        """Merge fields from local and server versions.

        For each field:
        - If both changed to same value: use that value
        - If only local changed: use local value
        - If only server changed: use server value
        - If both changed to different values: use local value (conflict)

        Args:
            base: Base version
            local: Local version
            server: Server version

        Returns:
            Merged version
        """
        if isinstance(local, Tab) and isinstance(server, Tab):
            return self._merge_tab_fields(base, local, server)
        elif isinstance(local, ClipboardItem) and isinstance(server, ClipboardItem):
            return self._merge_item_fields(base, local, server)
        elif isinstance(local, dict) and isinstance(server, dict):
            return self._merge_dict_fields(base, local, server)
        else:
            raise ValueError(f"Cannot merge incompatible types: {type(local)} and {type(server)}")

    def _merge_tab_fields(
        self,
        base: Optional[Tab],
        local: Tab,
        server: Tab,
    ) -> Tab:
        """Merge tab fields.

        Args:
            base: Base tab
            local: Local tab
            server: Server tab

        Returns:
            Merged tab
        """
        # Start with local version
        merged = Tab(
            id=local.id,
            name=local.name,
            icon=local.icon,
            max_items=local.max_items,
            store_items=local.store_items,
        )

        # Merge each field
        if base:
            # name
            if base.name != server.name and local.name == base.name:
                merged.name = server.name  # Server changed, local didn't
            # icon
            if base.icon != server.icon and local.icon == base.icon:
                merged.icon = server.icon
            # max_items
            if base.max_items != server.max_items and local.max_items == base.max_items:
                merged.max_items = server.max_items
            # store_items
            if base.store_items != server.store_items and local.store_items == base.store_items:
                merged.store_items = server.store_items

        return merged

    def _merge_item_fields(
        self,
        base: Optional[ClipboardItem],
        local: ClipboardItem,
        server: ClipboardItem,
    ) -> ClipboardItem:
        """Merge clipboard item fields.

        Args:
            base: Base item
            local: Local item
            server: Server item

        Returns:
            Merged item
        """
        # Start with local version
        merged = ClipboardItem(
            id=local.id,
            tab_id=local.tab_id,
            content_hash=local.content_hash,
            is_pinned=local.is_pinned,
            is_favorite=local.is_favorite,
            source_app=local.source_app,
            source_window_title=local.source_window_title,
        )

        # Merge each field
        if base:
            # is_pinned
            if base.is_pinned != server.is_pinned and local.is_pinned == base.is_pinned:
                merged.is_pinned = server.is_pinned
            # is_favorite
            if base.is_favorite != server.is_favorite and local.is_favorite == base.is_favorite:
                merged.is_favorite = server.is_favorite
            # content_hash - if different, prefer local (can't merge content)
            # source fields - prefer local (these are device-specific)

        return merged

    def _merge_dict_fields(
        self,
        base: Optional[Dict[str, Any]],
        local: Dict[str, Any],
        server: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Merge dictionary fields.

        Args:
            base: Base dict
            local: Local dict
            server: Server dict

        Returns:
            Merged dict
        """
        merged = local.copy()

        if base:
            # For each field in server
            for key, server_value in server.items():
                # Skip sync metadata
                if key in {
                    "sync_status",
                    "sync_version",
                    "device_id",
                    "vector_clock",
                    "local_modified_at",
                    "server_synced_at",
                    "sync_error",
                    "sync_retry_count",
                }:
                    continue

                base_value = base.get(key)
                local_value = local.get(key)

                # If server changed and local didn't, use server value
                if server_value != base_value and local_value == base_value:
                    merged[key] = server_value

        return merged

    def _get_modified_time(
        self, entity: Union[Tab, ClipboardItem, Dict[str, Any]]
    ) -> Optional[Any]:
        """Get modification timestamp from entity.

        Args:
            entity: Tab, ClipboardItem, or dict

        Returns:
            Timestamp if available
        """
        try:
            if isinstance(entity, (Tab, ClipboardItem)):
                return entity.local_modified_at
            elif isinstance(entity, dict):
                return entity.get("local_modified_at")
        except AttributeError:
            pass

        return None

    def _get_vector_clock(
        self, entity: Union[Tab, ClipboardItem, Dict[str, Any]]
    ) -> Optional[VectorClock]:
        """Get vector clock from entity.

        Args:
            entity: Tab, ClipboardItem, or dict

        Returns:
            VectorClock if available
        """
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

    def _set_vector_clock(
        self,
        entity: Union[Tab, ClipboardItem, Dict[str, Any]],
        clock: VectorClock,
    ) -> None:
        """Set vector clock on entity.

        Args:
            entity: Tab, ClipboardItem, or dict
            clock: Vector clock to set
        """
        clock_json = clock.to_json()

        try:
            if isinstance(entity, (Tab, ClipboardItem)):
                entity.vector_clock = clock_json
            elif isinstance(entity, dict):
                entity["vector_clock"] = clock_json
        except AttributeError as e:
            logger.warning("failed_to_set_vector_clock", error=str(e))
