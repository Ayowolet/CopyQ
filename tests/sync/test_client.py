"""Tests for sync client (Phase 7)."""

import pytest
from fastapi.testclient import TestClient

from copyqng.sync.client import SyncClient
from copyqng.sync.encryption import E2EEncryptor, KeyManager
from copyqng.sync.server.app import create_app


@pytest.fixture
def server_client():
    """Create test server client."""
    app = create_app()
    return TestClient(app)


@pytest.fixture
def encryptor():
    """Create encryptor."""
    import secrets
    master_key = secrets.token_bytes(32)
    return E2EEncryptor(master_key)


@pytest.fixture
def sync_client(encryptor):
    """Create sync client."""
    return SyncClient(
        server_url="http://testserver",
        encryptor=encryptor,
    )


class TestSyncClient:
    """Test sync client."""

    @pytest.mark.asyncio
    async def test_register_device(self, sync_client, server_client):
        """Test device registration."""
        # Monkey patch httpx to use test client
        import httpx
        from unittest.mock import AsyncMock, patch

        async def mock_post(self, url, **kwargs):
            # Extract path from URL
            path = url.split("testserver")[-1]
            response = server_client.post(path, **kwargs)

            class MockResponse:
                def __init__(self, response):
                    self._response = response

                def raise_for_status(self):
                    if self._response.status_code >= 400:
                        raise httpx.HTTPStatusError("Error", request=None, response=self._response)

                def json(self):
                    return self._response.json()

            return MockResponse(response)

        with patch.object(httpx.AsyncClient, "post", new=mock_post):
            device_id = await sync_client.register_device(
                "Test Device", "desktop", "test_public_key"
            )

        assert device_id is not None
        assert sync_client.device_id == device_id

    @pytest.mark.asyncio
    async def test_push_data(self, sync_client, encryptor, server_client):
        """Test pushing data."""
        import httpx
        from unittest.mock import patch

        # Register first
        async def mock_post(self, url, **kwargs):
            path = url.split("testserver")[-1]
            response = server_client.post(path, **kwargs)

            class MockResponse:
                def __init__(self, response):
                    self._response = response

                def raise_for_status(self):
                    pass

                def json(self):
                    return self._response.json()

            return MockResponse(response)

        with patch.object(httpx.AsyncClient, "post", new=mock_post):
            await sync_client.register_device("Test", "desktop", "key")

            # Push data
            result = await sync_client.push(
                entity_type="clipboard_item",
                entity_id="item-123",
                operation="create",
                data=b"test clipboard content",
                vector_clock='{"device_a": 1}',
            )

        assert result["success"] is True
        assert result["entity_id"] == "item-123"

    @pytest.mark.asyncio
    async def test_pull_data(self, sync_client, server_client):
        """Test pulling data."""
        import httpx
        from unittest.mock import patch

        async def mock_post(self, url, **kwargs):
            path = url.split("testserver")[-1]
            response = server_client.post(path, **kwargs)

            class MockResponse:
                def __init__(self, response):
                    self._response = response

                def raise_for_status(self):
                    pass

                def json(self):
                    return self._response.json()

            return MockResponse(response)

        with patch.object(httpx.AsyncClient, "post", new=mock_post):
            # Register and push
            await sync_client.register_device("Device1", "desktop", "key1")
            await sync_client.push(
                "tab", "tab-1", "create", b"tab data", '{"d1": 1}'
            )

            # Create second client and pull
            sync_client2 = SyncClient("http://testserver", sync_client.encryptor)
            await sync_client2.register_device("Device2", "desktop", "key2")

            items = await sync_client2.pull("tab", since_version=0)

        assert len(items) == 1
        assert items[0]["entity_id"] == "tab-1"

    @pytest.mark.asyncio
    async def test_decrypt(self, sync_client):
        """Test decrypting data."""
        # Encrypt some data
        plaintext = b"test data"
        encrypted = sync_client.encryptor.encrypt(plaintext)
        encrypted_json = encrypted.to_json()

        # Decrypt
        decrypted = sync_client.decrypt(encrypted_json)

        assert decrypted == plaintext

    @pytest.mark.asyncio
    async def test_health_check(self, sync_client, server_client):
        """Test health check."""
        import httpx
        from unittest.mock import patch

        async def mock_get(self, url, **kwargs):
            path = url.split("testserver")[-1]
            response = server_client.get(path)

            class MockResponse:
                def __init__(self, response):
                    self.status_code = response.status_code

            return MockResponse(response)

        with patch.object(httpx.AsyncClient, "get", new=mock_get):
            healthy = await sync_client.health_check()

        assert healthy is True
