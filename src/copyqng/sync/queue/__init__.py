"""Sync queue module for priority-based synchronization.

This module provides:
- SyncQueueManager: Priority queue with retry logic
- SyncQueueProcessor: Background processor for queue items
- Exponential backoff with jitter
- Deduplication and max retry limits
"""

from copyqng.sync.queue.manager import SyncPriority, SyncQueueManager
from copyqng.sync.queue.processor import SyncQueueProcessor

__all__ = [
    "SyncQueueManager",
    "SyncPriority",
    "SyncQueueProcessor",
]
