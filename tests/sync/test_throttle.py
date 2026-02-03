"""Tests for bandwidth throttling (Phase 5)."""

import asyncio
import time

import pytest

from copyqng.sync.throttle import RateLimiter, TokenBucket


class TestTokenBucket:
    """Test token bucket algorithm."""

    @pytest.mark.asyncio
    async def test_initialization(self):
        """Test bucket initialization."""
        bucket = TokenBucket(rate_kbps=1024)

        # Should start with full capacity
        available = bucket.get_available_tokens()
        assert available == 1024 * 2 * 1024  # Default burst = rate * 2

    @pytest.mark.asyncio
    async def test_consume_within_capacity(self):
        """Test consuming within capacity."""
        bucket = TokenBucket(rate_kbps=1024)

        # Consume 100KB (within capacity)
        wait_time = await bucket.consume(100 * 1024)

        # Should not wait
        assert wait_time == 0

    @pytest.mark.asyncio
    async def test_consume_exceeds_capacity(self):
        """Test consuming more than capacity."""
        bucket = TokenBucket(rate_kbps=100, burst_kbps=100)  # 100 KB/s, 100KB burst

        # Consume all tokens first
        await bucket.consume(100 * 1024)

        # Now consume more (should wait)
        start = time.monotonic()
        await bucket.consume(100 * 1024)
        elapsed = time.monotonic() - start

        # Should wait ~1 second (100KB at 100KB/s)
        assert elapsed >= 0.8  # Allow some margin

    @pytest.mark.asyncio
    async def test_token_refill(self):
        """Test that tokens refill over time."""
        bucket = TokenBucket(rate_kbps=1024)

        # Consume all tokens
        await bucket.consume(2048 * 1024)

        # Wait for refill
        await asyncio.sleep(0.5)

        # Should have refilled ~512KB (1024 KB/s * 0.5s)
        available = bucket.get_available_tokens()
        assert available >= 400 * 1024  # Allow some margin


class TestRateLimiter:
    """Test rate limiter."""

    @pytest.mark.asyncio
    async def test_initialization(self):
        """Test rate limiter initialization."""
        limiter = RateLimiter(
            upload_rate_kbps=512,
            download_rate_kbps=1024
        )

        assert limiter.upload_total == 0
        assert limiter.download_total == 0

    @pytest.mark.asyncio
    async def test_limit_upload(self):
        """Test upload rate limiting."""
        limiter = RateLimiter(upload_rate_kbps=1024)

        # Upload 100KB
        await limiter.limit_upload(100 * 1024)

        # Check stats
        stats = limiter.get_stats()
        assert stats["upload_total_mb"] > 0

    @pytest.mark.asyncio
    async def test_limit_download(self):
        """Test download rate limiting."""
        limiter = RateLimiter(download_rate_kbps=1024)

        # Download 100KB
        await limiter.limit_download(100 * 1024)

        # Check stats
        stats = limiter.get_stats()
        assert stats["download_total_mb"] > 0

    @pytest.mark.asyncio
    async def test_separate_upload_download(self):
        """Test that upload and download are rate limited separately."""
        limiter = RateLimiter(
            upload_rate_kbps=100,
            download_rate_kbps=200
        )

        # Upload and download in parallel
        start = time.monotonic()
        await asyncio.gather(
            limiter.limit_upload(150 * 1024),
            limiter.limit_download(150 * 1024)
        )
        elapsed = time.monotonic() - start

        # Download should be faster (higher rate)
        stats = limiter.get_stats()
        assert stats["upload_total_mb"] > 0
        assert stats["download_total_mb"] > 0

    @pytest.mark.asyncio
    async def test_get_stats(self):
        """Test getting bandwidth statistics."""
        limiter = RateLimiter()

        # Transfer some data
        await limiter.limit_upload(1024 * 1024)  # 1MB
        await limiter.limit_download(2048 * 1024)  # 2MB

        stats = limiter.get_stats()

        assert stats["upload_total_mb"] >= 1.0
        assert stats["download_total_mb"] >= 2.0
        assert "upload_available_kb" in stats
        assert "download_available_kb" in stats

    @pytest.mark.asyncio
    async def test_reset_stats(self):
        """Test resetting statistics."""
        limiter = RateLimiter()

        # Transfer data
        await limiter.limit_upload(1024 * 1024)

        # Reset stats
        limiter.reset_stats()

        assert limiter.upload_total == 0
        assert limiter.download_total == 0


class TestIntegration:
    """Integration tests for throttling."""

    @pytest.mark.asyncio
    async def test_realistic_upload_scenario(self):
        """Test realistic upload scenario with multiple transfers."""
        limiter = RateLimiter(upload_rate_kbps=500, upload_burst_kbps=100)  # 500 KB/s, small burst

        # Consume burst first
        await limiter.limit_upload(100 * 1024)

        # Upload 5 items of 100KB each (should throttle)
        items = [100 * 1024 for _ in range(5)]

        start = time.monotonic()
        for size in items:
            await limiter.limit_upload(size)
        elapsed = time.monotonic() - start

        # Should take ~1 second (500KB at 500KB/s)
        assert elapsed >= 0.8

        stats = limiter.get_stats()
        assert stats["upload_total_mb"] >= 0.5

    @pytest.mark.asyncio
    async def test_burst_capacity(self):
        """Test that burst capacity allows short bursts."""
        limiter = RateLimiter(
            upload_rate_kbps=100,  # 100 KB/s
            upload_burst_kbps=500  # 500 KB burst
        )

        # Upload 400KB (within burst)
        start = time.monotonic()
        await limiter.limit_upload(400 * 1024)
        elapsed = time.monotonic() - start

        # Should be fast (uses burst capacity)
        assert elapsed < 1.0
