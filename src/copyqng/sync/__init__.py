"""Cloud synchronization module for CopyQ-NG.

This module provides end-to-end encrypted cloud synchronization with:
- Zero-knowledge encryption (AES-256-GCM)
- Three-way merge conflict resolution
- Priority-based sync queue with retry logic
- Bandwidth throttling
- Sync history with rollback capability
- Checksums and verification
- Analytics and monitoring
"""

# Re-export encryption components
from copyqng.sync.encryption import E2EEncryptor, EncryptedPayload, KeyManager

# Re-export conflict resolution components
from copyqng.sync.conflict import (
    ConflictResolver,
    ConflictType,
    MergeResult,
    ResolutionResult,
    ResolutionStrategy,
    ThreeWayMerger,
    VectorClock,
)

# Re-export queue components
from copyqng.sync.queue import SyncPriority, SyncQueueManager, SyncQueueProcessor

# Re-export throttle components
from copyqng.sync.throttle import RateLimiter, TokenBucket

# Re-export verification components
from copyqng.sync.verification import ChecksumValidator

__all__ = [
    # Encryption
    "E2EEncryptor",
    "EncryptedPayload",
    "KeyManager",
    # Conflict Resolution
    "VectorClock",
    "ThreeWayMerger",
    "MergeResult",
    "ConflictType",
    "ConflictResolver",
    "ResolutionStrategy",
    "ResolutionResult",
    # Queue
    "SyncQueueManager",
    "SyncPriority",
    "SyncQueueProcessor",
    # Throttle
    "RateLimiter",
    "TokenBucket",
    # Verification
    "ChecksumValidator",
]
