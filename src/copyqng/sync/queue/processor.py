"""Background processor for sync queue.

This module provides background processing of the sync queue:
- Async processing loop
- Configurable batch size and interval
- Graceful shutdown
- Error handling and logging
"""

import asyncio
from typing import Callable, Optional

from copyqng.storage.models import SyncQueueItem
from copyqng.sync.queue.manager import SyncQueueManager
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class SyncQueueProcessor:
    """Background processor for sync queue.

    Continuously processes items from the sync queue in the background.
    Supports async processing with configurable intervals and batch sizes.

    Example:
        >>> async def sync_handler(item: SyncQueueItem) -> bool:
        ...     # Sync the item to server
        ...     success = await sync_to_server(item)
        ...     return success
        >>>
        >>> processor = SyncQueueProcessor(
        ...     sync_handler=sync_handler,
        ...     batch_size=10,
        ...     interval_seconds=5
        ... )
        >>> await processor.start()
    """

    def __init__(
        self,
        sync_handler: Callable[[SyncQueueItem], bool],
        queue_manager: Optional[SyncQueueManager] = None,
        batch_size: int = 10,
        interval_seconds: float = 5.0,
        event_callback: Optional[Callable[[str, dict], None]] = None,
    ):
        """Initialize sync queue processor.

        Args:
            sync_handler: Async function that processes a queue item
                         Should return True on success, False on failure
            queue_manager: SyncQueueManager instance (creates default if None)
            batch_size: Number of items to process per batch
            interval_seconds: Seconds to wait between processing batches
            event_callback: Optional callback for queue events (event_name, data)
        """
        self.sync_handler = sync_handler
        self.queue_manager = queue_manager or SyncQueueManager()
        self.batch_size = batch_size
        self.interval_seconds = interval_seconds
        self.event_callback = event_callback

        self._running = False
        self._task: Optional[asyncio.Task] = None

        logger.info(
            "sync_queue_processor_initialized",
            batch_size=batch_size,
            interval_seconds=interval_seconds,
        )

    async def start(self) -> None:
        """Start the background processor.

        Creates an async task that continuously processes the queue.

        Example:
            >>> processor = SyncQueueProcessor(sync_handler)
            >>> await processor.start()
            >>> # Processor now runs in background
        """
        if self._running:
            logger.warning("sync_queue_processor_already_running")
            return

        self._running = True
        self._task = asyncio.create_task(self._process_loop())

        logger.info("sync_queue_processor_started")

    async def stop(self, timeout: float = 10.0) -> None:
        """Stop the background processor gracefully.

        Waits for current batch to complete before stopping.

        Args:
            timeout: Maximum seconds to wait for graceful shutdown

        Example:
            >>> await processor.stop()
        """
        if not self._running:
            logger.warning("sync_queue_processor_not_running")
            return

        self._running = False

        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=timeout)
            except asyncio.TimeoutError:
                logger.warning("sync_queue_processor_shutdown_timeout")
                self._task.cancel()

        logger.info("sync_queue_processor_stopped")

    async def _process_loop(self) -> None:
        """Main processing loop (runs continuously).

        Dequeues items in batches and processes them.
        Handles errors and retries.
        """
        logger.info("sync_queue_processor_loop_started")

        while self._running:
            try:
                # Dequeue batch
                items = self.queue_manager.dequeue(limit=self.batch_size)

                if items:
                    logger.debug(
                        "sync_queue_batch_processing",
                        count=len(items),
                    )

                    # Process items
                    await self._process_batch(items)
                else:
                    # No items - wait before checking again
                    await asyncio.sleep(self.interval_seconds)

            except Exception as e:
                logger.error(
                    "sync_queue_processor_error",
                    error=str(e),
                    error_type=type(e).__name__,
                )
                # Wait before retrying
                await asyncio.sleep(self.interval_seconds)

        logger.info("sync_queue_processor_loop_stopped")

    async def _process_batch(self, items: list[SyncQueueItem]) -> None:
        """Process a batch of queue items.

        Args:
            items: List of queue items to process
        """
        for item in items:
            try:
                # Call sync handler
                if asyncio.iscoroutinefunction(self.sync_handler):
                    success = await self.sync_handler(item)
                else:
                    success = self.sync_handler(item)

                if success:
                    # Mark as completed
                    self.queue_manager.mark_completed(item)

                    logger.debug(
                        "sync_queue_item_processed_success",
                        entity_type=item.entity_type,
                        entity_id=item.entity_id,
                    )

                    # Emit success event
                    if self.event_callback:
                        await self._emit_event(
                            "sync_queue_item_completed",
                            {
                                "entity_type": item.entity_type,
                                "entity_id": item.entity_id,
                                "operation": item.operation,
                                "priority": item.priority,
                            },
                        )
                else:
                    # Mark as failed (will retry)
                    self.queue_manager.mark_failed(
                        item,
                        error="Sync handler returned False",
                        retry=True,
                    )

                    # Emit failure event
                    if self.event_callback:
                        await self._emit_event(
                            "sync_queue_item_failed",
                            {
                                "entity_type": item.entity_type,
                                "entity_id": item.entity_id,
                                "operation": item.operation,
                                "error": "Sync handler returned False",
                                "retry_count": item.retry_count,
                            },
                        )

            except Exception as e:
                # Mark as failed with error
                self.queue_manager.mark_failed(
                    item,
                    error=f"{type(e).__name__}: {str(e)}",
                    retry=True,
                )

                logger.error(
                    "sync_queue_item_processing_error",
                    entity_type=item.entity_type,
                    entity_id=item.entity_id,
                    error=str(e),
                    error_type=type(e).__name__,
                )

                # Emit error event
                if self.event_callback:
                    await self._emit_event(
                        "sync_queue_item_failed",
                        {
                            "entity_type": item.entity_type,
                            "entity_id": item.entity_id,
                            "operation": item.operation,
                            "error": f"{type(e).__name__}: {str(e)}",
                            "retry_count": item.retry_count,
                        },
                    )

    async def _emit_event(self, event_name: str, data: dict) -> None:
        """Emit event via callback.

        Args:
            event_name: Event name
            data: Event data
        """
        try:
            if asyncio.iscoroutinefunction(self.event_callback):
                await self.event_callback(event_name, data)
            else:
                self.event_callback(event_name, data)
        except Exception as e:
            logger.error(
                "event_callback_error",
                event_name=event_name,
                error=str(e),
            )

    def is_running(self) -> bool:
        """Check if processor is running.

        Returns:
            True if processor is running
        """
        return self._running

    async def process_one(self) -> bool:
        """Process a single item from the queue (for testing).

        Returns:
            True if an item was processed, False if queue was empty

        Example:
            >>> # Process one item synchronously
            >>> processed = await processor.process_one()
        """
        items = self.queue_manager.dequeue(limit=1)

        if not items:
            return False

        await self._process_batch(items)
        return True


class SyncQueueScheduler:
    """Manages periodic queue maintenance tasks.

    Runs periodic cleanup and maintenance on the sync queue:
    - Clear old completed items
    - Log queue statistics
    - Retry stuck items

    Example:
        >>> scheduler = SyncQueueScheduler(queue_manager)
        >>> await scheduler.start()
    """

    def __init__(
        self,
        queue_manager: Optional[SyncQueueManager] = None,
        cleanup_interval_seconds: float = 3600.0,  # 1 hour
        stats_interval_seconds: float = 300.0,  # 5 minutes
    ):
        """Initialize sync queue scheduler.

        Args:
            queue_manager: SyncQueueManager instance
            cleanup_interval_seconds: Seconds between cleanup runs
            stats_interval_seconds: Seconds between stats logging
        """
        self.queue_manager = queue_manager or SyncQueueManager()
        self.cleanup_interval_seconds = cleanup_interval_seconds
        self.stats_interval_seconds = stats_interval_seconds

        self._running = False
        self._cleanup_task: Optional[asyncio.Task] = None
        self._stats_task: Optional[asyncio.Task] = None

        logger.info("sync_queue_scheduler_initialized")

    async def start(self) -> None:
        """Start the scheduler tasks."""
        if self._running:
            logger.warning("sync_queue_scheduler_already_running")
            return

        self._running = True
        self._cleanup_task = asyncio.create_task(self._cleanup_loop())
        self._stats_task = asyncio.create_task(self._stats_loop())

        logger.info("sync_queue_scheduler_started")

    async def stop(self, timeout: float = 10.0) -> None:
        """Stop the scheduler tasks."""
        if not self._running:
            logger.warning("sync_queue_scheduler_not_running")
            return

        self._running = False

        # Wait for tasks to complete
        tasks = [t for t in [self._cleanup_task, self._stats_task] if t]

        if tasks:
            try:
                await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True), timeout=timeout)
            except asyncio.TimeoutError:
                logger.warning("sync_queue_scheduler_shutdown_timeout")
                for task in tasks:
                    task.cancel()

        logger.info("sync_queue_scheduler_stopped")

    async def _cleanup_loop(self) -> None:
        """Periodic cleanup task."""
        while self._running:
            try:
                await asyncio.sleep(self.cleanup_interval_seconds)

                # Clear old completed items (>7 days)
                removed = self.queue_manager.clear_completed(older_than_days=7)

                logger.info("sync_queue_cleanup_completed", removed=removed)

            except Exception as e:
                logger.error("sync_queue_cleanup_error", error=str(e))

    async def _stats_loop(self) -> None:
        """Periodic stats logging task."""
        while self._running:
            try:
                await asyncio.sleep(self.stats_interval_seconds)

                # Log queue stats
                stats = self.queue_manager.get_queue_stats()

                logger.info("sync_queue_stats_periodic", **stats)

            except Exception as e:
                logger.error("sync_queue_stats_error", error=str(e))
