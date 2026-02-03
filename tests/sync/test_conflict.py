"""Tests for conflict resolution (Phase 3).

This module tests:
- VectorClock for distributed ordering
- ThreeWayMerger for conflict detection
- ConflictResolver for resolution strategies
"""

import json
from datetime import datetime, timezone

import pytest

from copyqng.storage.models import ClipboardItem, Tab
from copyqng.sync.conflict import (
    ConflictResolver,
    ConflictType,
    MergeResult,
    ResolutionResult,
    ResolutionStrategy,
    ThreeWayMerger,
    VectorClock,
)


class TestVectorClock:
    """Test vector clock functionality."""

    def test_initialization(self):
        """Test vector clock initialization."""
        # Empty clock
        clock = VectorClock()
        assert clock.to_dict() == {}

        # With initial values
        clock = VectorClock({"device_a": 1, "device_b": 2})
        assert clock.get_version("device_a") == 1
        assert clock.get_version("device_b") == 2

    def test_increment(self):
        """Test incrementing device version."""
        clock = VectorClock()

        # First increment
        clock.increment("device_a")
        assert clock.get_version("device_a") == 1

        # Second increment
        clock.increment("device_a")
        assert clock.get_version("device_a") == 2

        # Different device
        clock.increment("device_b")
        assert clock.get_version("device_b") == 1
        assert clock.get_version("device_a") == 2

    def test_update_merge(self):
        """Test updating clock by merging with another."""
        clock_a = VectorClock({"device_a": 2, "device_b": 1})
        clock_b = VectorClock({"device_a": 1, "device_b": 3, "device_c": 1})

        clock_a.update(clock_b)

        # Should take max of each device
        assert clock_a.get_version("device_a") == 2  # max(2, 1)
        assert clock_a.get_version("device_b") == 3  # max(1, 3)
        assert clock_a.get_version("device_c") == 1  # max(0, 1)

    def test_happens_before(self):
        """Test happens-before relationship."""
        clock_a = VectorClock({"device_a": 1, "device_b": 2})
        clock_b = VectorClock({"device_a": 2, "device_b": 2})

        # clock_a happened before clock_b
        assert clock_a.happens_before(clock_b) is True
        assert clock_b.happens_before(clock_a) is False

    def test_happens_before_all_components(self):
        """Test happens-before with all components less."""
        clock_a = VectorClock({"device_a": 1, "device_b": 1})
        clock_b = VectorClock({"device_a": 2, "device_b": 2})

        assert clock_a.happens_before(clock_b) is True
        assert clock_b.happens_before(clock_a) is False

    def test_not_happens_before_equal(self):
        """Test that equal clocks don't have happens-before relationship."""
        clock_a = VectorClock({"device_a": 1, "device_b": 2})
        clock_b = VectorClock({"device_a": 1, "device_b": 2})

        assert clock_a.happens_before(clock_b) is False
        assert clock_b.happens_before(clock_a) is False

    def test_is_concurrent(self):
        """Test concurrent (conflicting) clocks."""
        # clock_a: device_a ahead
        clock_a = VectorClock({"device_a": 2, "device_b": 1})
        # clock_b: device_b ahead
        clock_b = VectorClock({"device_a": 1, "device_b": 2})

        # Neither happened before the other - concurrent
        assert clock_a.is_concurrent(clock_b) is True
        assert clock_b.is_concurrent(clock_a) is True

    def test_not_concurrent_ordered(self):
        """Test that ordered clocks are not concurrent."""
        clock_a = VectorClock({"device_a": 1, "device_b": 2})
        clock_b = VectorClock({"device_a": 2, "device_b": 2})

        assert clock_a.is_concurrent(clock_b) is False
        assert clock_b.is_concurrent(clock_a) is False

    def test_equality(self):
        """Test clock equality."""
        clock_a = VectorClock({"device_a": 1, "device_b": 2})
        clock_b = VectorClock({"device_a": 1, "device_b": 2})
        clock_c = VectorClock({"device_a": 1, "device_b": 3})

        assert clock_a == clock_b
        assert clock_a != clock_c

    def test_comparison_operators(self):
        """Test comparison operators."""
        clock_a = VectorClock({"device_a": 1, "device_b": 2})
        clock_b = VectorClock({"device_a": 2, "device_b": 2})

        assert clock_a < clock_b
        assert clock_a <= clock_b
        assert clock_b > clock_a
        assert clock_b >= clock_a

    def test_json_serialization(self):
        """Test JSON serialization and deserialization."""
        clock = VectorClock({"device_a": 1, "device_b": 2})

        # Serialize
        json_str = clock.to_json()
        assert isinstance(json_str, str)

        # Deserialize
        restored = VectorClock.from_json(json_str)
        assert restored == clock

    def test_from_dict(self):
        """Test creating clock from dictionary."""
        clock_dict = {"device_a": 5, "device_b": 3}
        clock = VectorClock.from_dict(clock_dict)

        assert clock.get_version("device_a") == 5
        assert clock.get_version("device_b") == 3

    def test_to_dict(self):
        """Test converting clock to dictionary."""
        clock = VectorClock({"device_a": 1, "device_b": 2})
        clock_dict = clock.to_dict()

        assert clock_dict == {"device_a": 1, "device_b": 2}
        # Should be a copy
        clock_dict["device_c"] = 3
        assert clock.get_version("device_c") == 0


class TestThreeWayMerger:
    """Test three-way merge algorithm."""

    def test_no_changes(self):
        """Test when all three versions are identical."""
        merger = ThreeWayMerger()

        base = {"name": "test", "value": 123}
        local = {"name": "test", "value": 123}
        server = {"name": "test", "value": 123}

        result = merger.merge(base, local, server)

        assert not result.has_conflict
        assert result.conflict_type == ConflictType.NO_CONFLICT
        assert result.resolved_version is not None

    def test_server_only_change(self):
        """Test when only server changed."""
        merger = ThreeWayMerger()

        base = {"name": "original", "value": 100}
        local = {"name": "original", "value": 100}
        server = {"name": "updated", "value": 200}

        result = merger.merge(base, local, server)

        assert not result.has_conflict
        assert result.conflict_type == ConflictType.SERVER_MODIFIED
        assert result.resolved_version == server

    def test_local_only_change(self):
        """Test when only local changed."""
        merger = ThreeWayMerger()

        base = {"name": "original", "value": 100}
        local = {"name": "updated", "value": 200}
        server = {"name": "original", "value": 100}

        result = merger.merge(base, local, server)

        assert not result.has_conflict
        assert result.conflict_type == ConflictType.LOCAL_MODIFIED
        assert result.resolved_version == local

    def test_both_made_same_change(self):
        """Test when both sides made identical changes."""
        merger = ThreeWayMerger()

        base = {"name": "original", "value": 100}
        local = {"name": "updated", "value": 200}
        server = {"name": "updated", "value": 200}

        result = merger.merge(base, local, server)

        assert not result.has_conflict
        assert result.conflict_type == ConflictType.NO_CONFLICT
        assert result.resolved_version == local

    def test_concurrent_conflict(self):
        """Test concurrent modifications (true conflict)."""
        merger = ThreeWayMerger()

        base = {"name": "original", "value": 100}
        local = {"name": "local_version", "value": 200}
        server = {"name": "server_version", "value": 300}

        result = merger.merge(base, local, server)

        assert result.has_conflict
        assert result.conflict_type == ConflictType.BOTH_MODIFIED

    def test_both_deleted(self):
        """Test when both sides deleted the item."""
        merger = ThreeWayMerger()

        base = {"name": "test"}
        local = None
        server = None

        result = merger.merge(base, local, server)

        assert not result.has_conflict
        assert result.conflict_type == ConflictType.BOTH_DELETED
        assert result.resolved_version is None

    def test_delete_update_conflict_local_deleted(self):
        """Test delete-update conflict (local deleted, server updated)."""
        merger = ThreeWayMerger()

        base = {"name": "original", "value": 100}
        local = None
        server = {"name": "updated", "value": 200}

        result = merger.merge(base, local, server)

        assert result.has_conflict
        assert result.conflict_type == ConflictType.DELETE_UPDATE

    def test_delete_update_conflict_server_deleted(self):
        """Test delete-update conflict (server deleted, local updated)."""
        merger = ThreeWayMerger()

        base = {"name": "original", "value": 100}
        local = {"name": "updated", "value": 200}
        server = None

        result = merger.merge(base, local, server)

        assert result.has_conflict
        assert result.conflict_type == ConflictType.DELETE_UPDATE

    def test_local_deleted_server_unchanged(self):
        """Test local deletion with unchanged server."""
        merger = ThreeWayMerger()

        base = {"name": "original"}
        local = None
        server = {"name": "original"}

        result = merger.merge(base, local, server)

        assert not result.has_conflict
        assert result.conflict_type == ConflictType.LOCAL_MODIFIED
        assert result.resolved_version is None

    def test_server_deleted_local_unchanged(self):
        """Test server deletion with unchanged local."""
        merger = ThreeWayMerger()

        base = {"name": "original"}
        local = {"name": "original"}
        server = None

        result = merger.merge(base, local, server)

        assert not result.has_conflict
        assert result.conflict_type == ConflictType.SERVER_MODIFIED
        assert result.resolved_version is None

    def test_vector_clock_ordering_local_before_server(self):
        """Test vector clock determines ordering (local before server)."""
        merger = ThreeWayMerger()

        base = {"name": "original", "vector_clock": '{"device_a": 0, "device_b": 0}'}
        local = {"name": "local", "vector_clock": '{"device_a": 1, "device_b": 0}'}
        server = {"name": "server", "vector_clock": '{"device_a": 1, "device_b": 1}'}

        result = merger.merge(base, local, server)

        # Local happened before server - use server
        assert not result.has_conflict
        assert result.conflict_type == ConflictType.SERVER_MODIFIED
        assert result.resolved_version == server

    def test_vector_clock_ordering_server_before_local(self):
        """Test vector clock determines ordering (server before local)."""
        merger = ThreeWayMerger()

        base = {"name": "original", "vector_clock": '{"device_a": 0, "device_b": 0}'}
        local = {"name": "local", "vector_clock": '{"device_a": 1, "device_b": 1}'}
        server = {"name": "server", "vector_clock": '{"device_a": 1, "device_b": 0}'}

        result = merger.merge(base, local, server)

        # Server happened before local - use local
        assert not result.has_conflict
        assert result.conflict_type == ConflictType.LOCAL_MODIFIED
        assert result.resolved_version == local

    def test_vector_clock_concurrent(self):
        """Test vector clock detects concurrent changes."""
        merger = ThreeWayMerger()

        base = {"name": "original", "vector_clock": '{"device_a": 0, "device_b": 0}'}
        local = {"name": "local", "vector_clock": '{"device_a": 2, "device_b": 0}'}
        server = {"name": "server", "vector_clock": '{"device_a": 0, "device_b": 2}'}

        result = merger.merge(base, local, server)

        # Concurrent - conflict
        assert result.has_conflict
        assert result.conflict_type == ConflictType.BOTH_MODIFIED

    def test_tab_equality(self):
        """Test tab equality checking."""
        merger = ThreeWayMerger()

        tab_a = Tab(name="clipboard", icon="clipboard", max_items=200)
        tab_b = Tab(name="clipboard", icon="clipboard", max_items=200)
        tab_c = Tab(name="clipboard", icon="different", max_items=200)

        assert merger._equals(tab_a, tab_b) is True
        assert merger._equals(tab_a, tab_c) is False

    def test_clipboard_item_equality(self):
        """Test clipboard item equality checking."""
        merger = ThreeWayMerger()

        item_a = ClipboardItem(
            tab_id="tab1",
            content_hash="abc123",
            is_pinned=True,
            is_favorite=False,
        )
        item_b = ClipboardItem(
            tab_id="tab1",
            content_hash="abc123",
            is_pinned=True,
            is_favorite=False,
        )
        item_c = ClipboardItem(
            tab_id="tab1",
            content_hash="abc123",
            is_pinned=False,
            is_favorite=False,
        )

        assert merger._equals(item_a, item_b) is True
        assert merger._equals(item_a, item_c) is False


class TestConflictResolver:
    """Test conflict resolution strategies."""

    def test_no_conflict_resolution(self):
        """Test resolving a non-conflict."""
        resolver = ConflictResolver()

        # Create merge result with no conflict
        result = MergeResult(
            has_conflict=False,
            conflict_type=ConflictType.NO_CONFLICT,
            resolved_version={"name": "test"},
            base_version=None,
            local_version={"name": "test"},
            server_version={"name": "test"},
        )

        resolution = resolver.resolve(result)

        assert resolution.resolved is True
        assert resolution.resolved_version == {"name": "test"}

    def test_local_wins_strategy(self):
        """Test local wins resolution strategy."""
        resolver = ConflictResolver(ResolutionStrategy.LOCAL_WINS)

        local = {"name": "local"}
        server = {"name": "server"}

        result = MergeResult(
            has_conflict=True,
            conflict_type=ConflictType.BOTH_MODIFIED,
            resolved_version=None,
            base_version={"name": "base"},
            local_version=local,
            server_version=server,
        )

        resolution = resolver.resolve(result)

        assert resolution.resolved is True
        assert resolution.resolved_version == local
        assert resolution.strategy_used == ResolutionStrategy.LOCAL_WINS

    def test_server_wins_strategy(self):
        """Test server wins resolution strategy."""
        resolver = ConflictResolver(ResolutionStrategy.SERVER_WINS)

        local = {"name": "local"}
        server = {"name": "server"}

        result = MergeResult(
            has_conflict=True,
            conflict_type=ConflictType.BOTH_MODIFIED,
            resolved_version=None,
            base_version={"name": "base"},
            local_version=local,
            server_version=server,
        )

        resolution = resolver.resolve(result)

        assert resolution.resolved is True
        assert resolution.resolved_version == server
        assert resolution.strategy_used == ResolutionStrategy.SERVER_WINS

    def test_latest_wins_strategy(self):
        """Test latest wins resolution strategy."""
        resolver = ConflictResolver(ResolutionStrategy.LATEST_WINS)

        # Local is newer
        local = {
            "name": "local",
            "local_modified_at": datetime(2024, 1, 2, tzinfo=timezone.utc),
        }
        server = {
            "name": "server",
            "local_modified_at": datetime(2024, 1, 1, tzinfo=timezone.utc),
        }

        result = MergeResult(
            has_conflict=True,
            conflict_type=ConflictType.BOTH_MODIFIED,
            resolved_version=None,
            base_version={"name": "base"},
            local_version=local,
            server_version=server,
        )

        resolution = resolver.resolve(result)

        assert resolution.resolved is True
        assert resolution.resolved_version == local
        assert resolution.strategy_used == ResolutionStrategy.LATEST_WINS

    def test_latest_wins_server_newer(self):
        """Test latest wins when server is newer."""
        resolver = ConflictResolver(ResolutionStrategy.LATEST_WINS)

        # Server is newer
        local = {
            "name": "local",
            "local_modified_at": datetime(2024, 1, 1, tzinfo=timezone.utc),
        }
        server = {
            "name": "server",
            "local_modified_at": datetime(2024, 1, 2, tzinfo=timezone.utc),
        }

        result = MergeResult(
            has_conflict=True,
            conflict_type=ConflictType.BOTH_MODIFIED,
            resolved_version=None,
            base_version={"name": "base"},
            local_version=local,
            server_version=server,
        )

        resolution = resolver.resolve(result)

        assert resolution.resolved is True
        assert resolution.resolved_version == server

    def test_manual_resolution_no_callback(self):
        """Test manual resolution without callback."""
        resolver = ConflictResolver(ResolutionStrategy.MANUAL)

        result = MergeResult(
            has_conflict=True,
            conflict_type=ConflictType.BOTH_MODIFIED,
            resolved_version=None,
            base_version={"name": "base"},
            local_version={"name": "local"},
            server_version={"name": "server"},
        )

        resolution = resolver.resolve(result)

        assert resolution.resolved is False
        assert resolution.user_input_required is True
        assert resolution.strategy_used == ResolutionStrategy.MANUAL

    def test_manual_resolution_with_callback(self):
        """Test manual resolution with callback."""

        def manual_callback(base, local, server):
            return local  # Choose local

        resolver = ConflictResolver(ResolutionStrategy.MANUAL, manual_resolver=manual_callback)

        result = MergeResult(
            has_conflict=True,
            conflict_type=ConflictType.BOTH_MODIFIED,
            resolved_version=None,
            base_version={"name": "base"},
            local_version={"name": "local"},
            server_version={"name": "server"},
        )

        resolution = resolver.resolve(result)

        assert resolution.resolved is True
        assert resolution.resolved_version == {"name": "local"}
        assert resolution.strategy_used == ResolutionStrategy.MANUAL

    def test_local_wins_delete_conflict(self):
        """Test local wins with deletion."""
        resolver = ConflictResolver(ResolutionStrategy.LOCAL_WINS)

        result = MergeResult(
            has_conflict=True,
            conflict_type=ConflictType.DELETE_UPDATE,
            resolved_version=None,
            base_version={"name": "base"},
            local_version=None,  # Local deleted
            server_version={"name": "server"},
        )

        resolution = resolver.resolve(result)

        assert resolution.resolved is True
        assert resolution.resolved_version is None  # Deletion wins

    def test_server_wins_delete_conflict(self):
        """Test server wins with deletion."""
        resolver = ConflictResolver(ResolutionStrategy.SERVER_WINS)

        result = MergeResult(
            has_conflict=True,
            conflict_type=ConflictType.DELETE_UPDATE,
            resolved_version=None,
            base_version={"name": "base"},
            local_version={"name": "local"},
            server_version=None,  # Server deleted
        )

        resolution = resolver.resolve(result)

        assert resolution.resolved is True
        assert resolution.resolved_version is None  # Deletion wins

    def test_merge_strategy_dict(self):
        """Test merge strategy with dictionaries."""
        resolver = ConflictResolver(ResolutionStrategy.MERGE)

        base = {"name": "original", "value": 100, "flag": False}
        local = {"name": "local_change", "value": 100, "flag": False}
        server = {"name": "original", "value": 200, "flag": True}

        result = MergeResult(
            has_conflict=True,
            conflict_type=ConflictType.BOTH_MODIFIED,
            resolved_version=None,
            base_version=base,
            local_version=local,
            server_version=server,
        )

        resolution = resolver.resolve(result)

        assert resolution.resolved is True
        # Should merge: local changed name, server changed value and flag
        merged = resolution.resolved_version
        assert merged["name"] == "local_change"  # Local change
        assert merged["value"] == 200  # Server change
        assert merged["flag"] is True  # Server change


class TestIntegration:
    """Integration tests for conflict resolution."""

    def test_full_conflict_resolution_flow(self):
        """Test complete conflict detection and resolution flow."""
        merger = ThreeWayMerger()
        resolver = ConflictResolver(ResolutionStrategy.SERVER_WINS)

        # Create a conflict
        base = {"name": "original", "value": 100}
        local = {"name": "local_update", "value": 150}
        server = {"name": "server_update", "value": 200}

        # Detect conflict
        merge_result = merger.merge(base, local, server)
        assert merge_result.has_conflict

        # Resolve conflict
        resolution = resolver.resolve(merge_result)
        assert resolution.resolved
        assert resolution.resolved_version == server

    def test_sequential_updates_no_conflict(self):
        """Test sequential updates don't cause conflicts."""
        merger = ThreeWayMerger()

        base = {
            "name": "original",
            "vector_clock": '{"device_a": 1, "device_b": 0}',
        }
        local = {
            "name": "original",
            "vector_clock": '{"device_a": 1, "device_b": 0}',
        }
        server = {
            "name": "updated",
            "vector_clock": '{"device_a": 1, "device_b": 1}',
        }

        result = merger.merge(base, local, server)

        # Should detect server-only change (no conflict)
        assert not result.has_conflict
        assert result.conflict_type == ConflictType.SERVER_MODIFIED
        assert result.resolved_version == server

    def test_complex_vector_clock_scenario(self):
        """Test complex multi-device vector clock scenario."""
        merger = ThreeWayMerger()

        # Base: both devices at version 1
        base = {
            "name": "original",
            "vector_clock": '{"device_a": 1, "device_b": 1}',
        }

        # Local: device_a incremented
        local = {
            "name": "from_a",
            "vector_clock": '{"device_a": 2, "device_b": 1}',
        }

        # Server: device_b incremented
        server = {
            "name": "from_b",
            "vector_clock": '{"device_a": 1, "device_b": 2}',
        }

        result = merger.merge(base, local, server)

        # Concurrent modifications - conflict
        assert result.has_conflict
        assert result.conflict_type == ConflictType.BOTH_MODIFIED
