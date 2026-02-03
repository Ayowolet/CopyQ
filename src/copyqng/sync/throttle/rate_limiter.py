"""Token bucket rate limiter for bandwidth throttling."""

import asyncio
import time
from typing import Optional

from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class TokenBucket:
    """Token bucket algorithm for rate limiting.

    Tokens are added at a constant rate (rate_kbps).
    Each operation consumes tokens equal to data size.
    If insufficient tokens, operation waits until enough tokens available.
    """

    def __init__(self, rate_kbps: float, burst_kbps: Optional[float] = None):
        """Initialize token bucket.

        Args:
            rate_kbps: Rate limit in KB/s
            burst_kbps: Burst capacity in KB (defaults to rate * 2)
        """
        self.rate_bytes_per_sec = rate_kbps * 1024  # Convert KB/s to bytes/s
        self.capacity = (burst_kbps or rate_kbps * 2) * 1024  # Burst capacity in bytes
        self.tokens = self.capacity  # Start with full bucket
        self.last_update = time.monotonic()
        self._lock = asyncio.Lock()

        logger.debug(
            "token_bucket_initialized",
            rate_kbps=rate_kbps,
            capacity_kb=self.capacity / 1024,
        )

    async def consume(self, bytes_count: int) -> float:
        """Consume tokens for data transfer.

        Args:
            bytes_count: Number of bytes to transfer

        Returns:
            Time waited in seconds

        Example:
            >>> bucket = TokenBucket(rate_kbps=1024)
            >>> await bucket.consume(1024 * 100)  # 100KB
        """
        async with self._lock:
            # Refill tokens based on time elapsed
            now = time.monotonic()
            elapsed = now - self.last_update
            self.tokens = min(
                self.capacity,
                self.tokens + (elapsed * self.rate_bytes_per_sec)
            )
            self.last_update = now

            wait_time = 0.0

            # If not enough tokens, wait
            if bytes_count > self.tokens:
                wait_time = (bytes_count - self.tokens) / self.rate_bytes_per_sec
                logger.debug(
                    "rate_limit_waiting",
                    bytes=bytes_count,
                    available_tokens=self.tokens,
                    wait_seconds=wait_time,
                )
                await asyncio.sleep(wait_time)

                # Refill after waiting
                self.tokens = min(self.capacity, self.tokens + (wait_time * self.rate_bytes_per_sec))
                self.last_update = time.monotonic()

            # Consume tokens
            self.tokens -= bytes_count

            return wait_time

    def get_available_tokens(self) -> float:
        """Get currently available tokens (bytes).

        Returns:
            Available tokens in bytes
        """
        now = time.monotonic()
        elapsed = now - self.last_update
        return min(
            self.capacity,
            self.tokens + (elapsed * self.rate_bytes_per_sec)
        )


class RateLimiter:
    """Rate limiter with separate upload/download buckets."""

    def __init__(
        self,
        upload_rate_kbps: float = 1024,
        download_rate_kbps: float = 2048,
        upload_burst_kbps: Optional[float] = None,
        download_burst_kbps: Optional[float] = None,
    ):
        """Initialize rate limiter.

        Args:
            upload_rate_kbps: Upload rate limit in KB/s
            download_rate_kbps: Download rate limit in KB/s
            upload_burst_kbps: Upload burst capacity in KB
            download_burst_kbps: Download burst capacity in KB
        """
        self.upload_bucket = TokenBucket(upload_rate_kbps, upload_burst_kbps)
        self.download_bucket = TokenBucket(download_rate_kbps, download_burst_kbps)

        self.upload_total = 0
        self.download_total = 0
        self.upload_wait_total = 0.0
        self.download_wait_total = 0.0

        logger.info(
            "rate_limiter_initialized",
            upload_kbps=upload_rate_kbps,
            download_kbps=download_rate_kbps,
        )

    async def limit_upload(self, bytes_count: int) -> None:
        """Apply rate limit to upload.

        Args:
            bytes_count: Number of bytes to upload
        """
        wait_time = await self.upload_bucket.consume(bytes_count)
        self.upload_total += bytes_count
        self.upload_wait_total += wait_time

        if wait_time > 0.1:
            logger.debug(
                "upload_throttled",
                bytes=bytes_count,
                wait_seconds=wait_time,
                total_uploaded_mb=self.upload_total / 1024 / 1024,
            )

    async def limit_download(self, bytes_count: int) -> None:
        """Apply rate limit to download.

        Args:
            bytes_count: Number of bytes to download
        """
        wait_time = await self.download_bucket.consume(bytes_count)
        self.download_total += bytes_count
        self.download_wait_total += wait_time

        if wait_time > 0.1:
            logger.debug(
                "download_throttled",
                bytes=bytes_count,
                wait_seconds=wait_time,
                total_downloaded_mb=self.download_total / 1024 / 1024,
            )

    def get_stats(self) -> dict:
        """Get bandwidth usage statistics.

        Returns:
            Dictionary with upload/download stats
        """
        return {
            "upload_total_mb": self.upload_total / 1024 / 1024,
            "download_total_mb": self.download_total / 1024 / 1024,
            "upload_wait_seconds": self.upload_wait_total,
            "download_wait_seconds": self.download_wait_total,
            "upload_available_kb": self.upload_bucket.get_available_tokens() / 1024,
            "download_available_kb": self.download_bucket.get_available_tokens() / 1024,
        }

    def reset_stats(self) -> None:
        """Reset bandwidth statistics."""
        self.upload_total = 0
        self.download_total = 0
        self.upload_wait_total = 0.0
        self.download_wait_total = 0.0

        logger.info("rate_limiter_stats_reset")
