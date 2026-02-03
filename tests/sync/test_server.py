"""Tests for FastAPI sync server (Phase 6)."""

import pytest
from fastapi.testclient import TestClient

from copyqng.sync.server.app import create_app
from copyqng.sync.server import app as server_app


@pytest.fixture(autouse=True)
def clean_storage():
    """Clear server storage before each test."""
    server_app.devices.clear()
    server_app.sync_data.clear()
    server_app.sync_versions.clear()
    yield
    # Cleanup after test
    server_app.devices.clear()
    server_app.sync_data.clear()
    server_app.sync_versions.clear()


@pytest.fixture
def client():
    """Create test client."""
    app = create_app()
    return TestClient(app)


class TestServerBasics:
    """Test basic server endpoints."""

    def test_root_endpoint(self, client):
        """Test root endpoint."""
        response = client.get("/")
        assert response.status_code == 200
        assert "message" in response.json()

    def test_health_endpoint(self, client):
        """Test health check."""
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"


class TestDeviceManagement:
    """Test device registration."""

    def test_register_device(self, client):
        """Test device registration."""
        response = client.post(
            "/api/v1/devices/register",
            json={
                "device_name": "Test Device",
                "device_type": "desktop",
                "public_key": "test_public_key_123",
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert "device_id" in data
        assert data["device_name"] == "Test Device"

    def test_list_devices(self, client):
        """Test listing devices."""
        # Register a device first
        client.post(
            "/api/v1/devices/register",
            json={
                "device_name": "Test Device",
                "device_type": "desktop",
                "public_key": "test_key",
            },
        )

        # List devices
        response = client.get("/api/v1/devices")
        assert response.status_code == 200
        assert "devices" in response.json()

    def test_unregister_device(self, client):
        """Test device unregistration."""
        # Register device
        register_response = client.post(
            "/api/v1/devices/register",
            json={
                "device_name": "Test Device",
                "device_type": "desktop",
                "public_key": "test_key",
            },
        )
        device_id = register_response.json()["device_id"]

        # Unregister
        response = client.delete(f"/api/v1/devices/{device_id}")
        assert response.status_code == 200
        assert response.json()["success"] is True


class TestSyncOperations:
    """Test sync push/pull operations."""

    def test_sync_push(self, client):
        """Test pushing sync data."""
        # Register device first
        register_response = client.post(
            "/api/v1/devices/register",
            json={
                "device_name": "Test Device",
                "device_type": "desktop",
                "public_key": "test_key",
            },
        )
        device_id = register_response.json()["device_id"]

        # Push data
        response = client.post(
            "/api/v1/sync/push",
            json={
                "entity_type": "clipboard_item",
                "entity_id": "item-123",
                "operation": "create",
                "encrypted_data": "encrypted_payload_base64",
                "checksum": "abc123",
                "vector_clock": '{"device_a": 1}',
                "device_id": device_id,
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["entity_id"] == "item-123"
        assert data["conflict"] is False

    def test_sync_push_unauthorized(self, client):
        """Test push with unregistered device."""
        response = client.post(
            "/api/v1/sync/push",
            json={
                "entity_type": "clipboard_item",
                "entity_id": "item-123",
                "operation": "create",
                "encrypted_data": "encrypted_payload",
                "checksum": "abc123",
                "vector_clock": '{"device_a": 1}',
                "device_id": "invalid_device_id",
            },
        )

        assert response.status_code == 401

    def test_sync_pull(self, client):
        """Test pulling sync data."""
        # Register device
        register_response = client.post(
            "/api/v1/devices/register",
            json={
                "device_name": "Test Device",
                "device_type": "desktop",
                "public_key": "test_key",
            },
        )
        device_id = register_response.json()["device_id"]

        # Push some data first
        client.post(
            "/api/v1/sync/push",
            json={
                "entity_type": "tab",
                "entity_id": "tab-123",
                "operation": "create",
                "encrypted_data": "encrypted_tab_data",
                "checksum": "def456",
                "vector_clock": '{"device_a": 1}',
                "device_id": device_id,
            },
        )

        # Register second device
        register_response2 = client.post(
            "/api/v1/devices/register",
            json={
                "device_name": "Device 2",
                "device_type": "desktop",
                "public_key": "test_key_2",
            },
        )
        device_id2 = register_response2.json()["device_id"]

        # Pull data from device 2
        response = client.post(
            "/api/v1/sync/pull",
            json={
                "entity_type": "tab",
                "since_version": 0,
                "device_id": device_id2,
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert len(data["items"]) == 1
        assert data["items"][0]["entity_id"] == "tab-123"

    def test_sync_pull_excludes_own_data(self, client):
        """Test that pull excludes device's own data."""
        # Register device
        register_response = client.post(
            "/api/v1/devices/register",
            json={
                "device_name": "Solo Device",
                "device_type": "desktop",
                "public_key": "test_key_solo",
            },
        )
        device_id = register_response.json()["device_id"]

        # Push data with unique entity_id
        unique_id = f"unique-item-{device_id[:8]}"
        client.post(
            "/api/v1/sync/push",
            json={
                "entity_type": "clipboard_item",
                "entity_id": unique_id,
                "operation": "create",
                "encrypted_data": "encrypted_data_solo",
                "checksum": "xyz789solo",
                "vector_clock": '{"device_solo": 1}',
                "device_id": device_id,
            },
        )

        # Pull from same device
        response = client.post(
            "/api/v1/sync/pull",
            json={
                "entity_type": "clipboard_item",
                "since_version": 0,
                "device_id": device_id,
            },
        )

        assert response.status_code == 200
        data = response.json()
        # Should not include own data
        own_items = [item for item in data["items"] if item["entity_id"] == unique_id]
        assert len(own_items) == 0


class TestConflictDetection:
    """Test conflict detection."""

    def test_conflict_detection_different_devices(self, client):
        """Test conflict when different devices modify same item."""
        # Register two devices
        device1_response = client.post(
            "/api/v1/devices/register",
            json={
                "device_name": "Device 1",
                "device_type": "desktop",
                "public_key": "key1",
            },
        )
        device1_id = device1_response.json()["device_id"]

        device2_response = client.post(
            "/api/v1/devices/register",
            json={
                "device_name": "Device 2",
                "device_type": "mobile",
                "public_key": "key2",
            },
        )
        device2_id = device2_response.json()["device_id"]

        # Device 1 pushes item
        client.post(
            "/api/v1/sync/push",
            json={
                "entity_type": "clipboard_item",
                "entity_id": "shared-item",
                "operation": "create",
                "encrypted_data": "data_from_device1",
                "checksum": "checksum1",
                "vector_clock": '{"device1": 1}',
                "device_id": device1_id,
            },
        )

        # Device 2 pushes same item (conflict)
        response = client.post(
            "/api/v1/sync/push",
            json={
                "entity_type": "clipboard_item",
                "entity_id": "shared-item",
                "operation": "update",
                "encrypted_data": "data_from_device2",
                "checksum": "checksum2",
                "vector_clock": '{"device2": 1}',
                "device_id": device2_id,
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["conflict"] is True
        assert data["conflict_data"] == "data_from_device1"
