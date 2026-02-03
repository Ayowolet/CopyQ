"""Conflict resolution module for distributed synchronization.

This module provides:
- VectorClock: Distributed ordering and conflict detection
- ThreeWayMerger: Base-local-server merge algorithm
- ConflictResolver: Manual and automatic conflict resolution strategies
"""

from copyqng.sync.conflict.merger import ConflictType, MergeResult, ThreeWayMerger
from copyqng.sync.conflict.resolver import ConflictResolver, ResolutionResult, ResolutionStrategy
from copyqng.sync.conflict.vector_clock import VectorClock

__all__ = [
    "VectorClock",
    "ThreeWayMerger",
    "MergeResult",
    "ConflictType",
    "ConflictResolver",
    "ResolutionStrategy",
    "ResolutionResult",
]
