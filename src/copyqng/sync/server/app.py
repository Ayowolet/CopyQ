"""FastAPI sync server application."""

from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Header, WebSocket
from fastapi.middleware.cors import CORSMiddleware

from copyqng.sync.server.models import (
    DeviceRegisterRequest,
    DeviceRegisterResponse,
    SyncPullRequest,
    SyncPullResponse,
    SyncRequest,
    SyncResponse,
)
from copyqng.sync.server.websocket import get_connection_manager, websocket_endpoint
from copyqng.sync.realtime.events import EventMessage, RealtimeEvent
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)

# In-memory storage (replace with database in production)
devices = {}
sync_data = {}  # entity_type:entity_id -> data
sync_versions = {}  # entity_type -> version counter


def create_app() -> FastAPI:
    """Create FastAPI application.

    Returns:
        FastAPI application instance
    """
    app = FastAPI(
        title="CopyQ-NG Sync Server",
        description="End-to-end encrypted clipboard synchronization server",
        version="1.0.0",
    )

    # CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/")
    async def root():
        """Root endpoint."""
        return {"message": "CopyQ-NG Sync Server", "version": "1.0.0"}

    @app.get("/health")
    async def health():
        """Health check endpoint."""
        return {"status": "healthy", "timestamp": datetime.now(timezone.utc).isoformat()}

    @app.websocket("/ws/sync/{device_id}")
    async def websocket_handler(websocket: WebSocket, device_id: str):
        """WebSocket endpoint for real-time events."""
        await websocket_endpoint(websocket, device_id)

    @app.post("/api/v1/devices/register", response_model=DeviceRegisterResponse)
    async def register_device(request: DeviceRegisterRequest):
        """Register a new device.

        Args:
            request: Device registration request

        Returns:
            Device registration response
        """
        device_id = str(uuid4())

        devices[device_id] = {
            "device_id": device_id,
            "device_name": request.device_name,
            "device_type": request.device_type,
            "public_key": request.public_key,
            "registered_at": datetime.now(timezone.utc),
            "last_seen": datetime.now(timezone.utc),
        }

        logger.info(
            "device_registered",
            device_id=device_id,
            device_name=request.device_name,
            device_type=request.device_type,
        )

        return DeviceRegisterResponse(
            device_id=device_id,
            device_name=request.device_name,
            registered_at=devices[device_id]["registered_at"],
        )

    @app.post("/api/v1/sync/push", response_model=SyncResponse)
    async def sync_push(request: SyncRequest, authorization: Optional[str] = Header(None)):
        """Push sync data to server.

        Args:
            request: Sync request
            authorization: Device authorization token

        Returns:
            Sync response
        """
        # Validate device
        if request.device_id not in devices:
            raise HTTPException(status_code=401, detail="Device not registered")

        # Update last seen
        devices[request.device_id]["last_seen"] = datetime.now(timezone.utc)

        # Generate key for storage
        key = f"{request.entity_type}:{request.entity_id}"

        # Check for conflicts
        conflict = False
        conflict_data = None

        if key in sync_data:
            # Simple conflict detection - could use vector clocks here
            existing = sync_data[key]
            if existing["device_id"] != request.device_id:
                conflict = True
                conflict_data = existing["encrypted_data"]

        # Store data (server never decrypts)
        if request.entity_type not in sync_versions:
            sync_versions[request.entity_type] = 0

        sync_versions[request.entity_type] += 1
        server_version = sync_versions[request.entity_type]

        sync_data[key] = {
            "entity_type": request.entity_type,
            "entity_id": request.entity_id,
            "operation": request.operation,
            "encrypted_data": request.encrypted_data,
            "checksum": request.checksum,
            "vector_clock": request.vector_clock,
            "device_id": request.device_id,
            "server_version": server_version,
            "updated_at": datetime.now(timezone.utc),
        }

        logger.info(
            "sync_pushed",
            entity_type=request.entity_type,
            entity_id=request.entity_id,
            device_id=request.device_id,
            conflict=conflict,
        )

        # Broadcast sync event via WebSocket
        manager = get_connection_manager()
        event = EventMessage(
            type="event",
            event_name=RealtimeEvent.SYNC_COMPLETED,
            device_id=request.device_id,
            data={
                "entity_type": request.entity_type,
                "entity_id": request.entity_id,
                "operation": request.operation,
                "server_version": server_version,
            },
        )
        await manager.broadcast_event(event, exclude_device=request.device_id)

        # Broadcast conflict event if detected
        if conflict:
            conflict_event = EventMessage(
                type="event",
                event_name=RealtimeEvent.CONFLICT_DETECTED,
                device_id=request.device_id,
                data={
                    "entity_type": request.entity_type,
                    "entity_id": request.entity_id,
                },
            )
            await manager.broadcast_event(conflict_event)

        return SyncResponse(
            success=True,
            entity_id=request.entity_id,
            server_version=server_version,
            conflict=conflict,
            conflict_data=conflict_data,
        )

    @app.post("/api/v1/sync/pull", response_model=SyncPullResponse)
    async def sync_pull(request: SyncPullRequest, authorization: Optional[str] = Header(None)):
        """Pull sync data from server.

        Args:
            request: Sync pull request
            authorization: Device authorization token

        Returns:
            Sync pull response with encrypted data
        """
        # Validate device
        if request.device_id not in devices:
            raise HTTPException(status_code=401, detail="Device not registered")

        # Update last seen
        devices[request.device_id]["last_seen"] = datetime.now(timezone.utc)

        # Get items of requested type since version
        since_version = request.since_version or 0
        items = []

        for key, data in sync_data.items():
            if data["entity_type"] == request.entity_type:
                if data["server_version"] > since_version:
                    # Exclude device's own data
                    if data["device_id"] != request.device_id:
                        items.append(data)

        # Get latest version
        latest_version = sync_versions.get(request.entity_type, 0)

        logger.info(
            "sync_pulled",
            entity_type=request.entity_type,
            device_id=request.device_id,
            items_count=len(items),
            since_version=since_version,
        )

        # Emit pull completion event (for monitoring/tracking)
        if items:
            manager = get_connection_manager()
            pull_event = EventMessage(
                type="event",
                event_name=RealtimeEvent.SYNC_COMPLETED,
                device_id=request.device_id,
                data={
                    "entity_type": request.entity_type,
                    "operation": "pull",
                    "items_count": len(items),
                    "since_version": since_version,
                    "latest_version": latest_version,
                },
            )
            # Send only to the requesting device (not a broadcast)
            await manager.send_to_device(request.device_id, pull_event)

        return SyncPullResponse(items=items, latest_version=latest_version)

    @app.get("/api/v1/devices")
    async def list_devices(authorization: Optional[str] = Header(None)):
        """List all registered devices.

        Returns:
            List of devices
        """
        return {"devices": list(devices.values()), "total": len(devices)}

    @app.delete("/api/v1/devices/{device_id}")
    async def unregister_device(device_id: str, authorization: Optional[str] = Header(None)):
        """Unregister a device.

        Args:
            device_id: Device ID to unregister

        Returns:
            Success response
        """
        if device_id not in devices:
            raise HTTPException(status_code=404, detail="Device not found")

        del devices[device_id]

        logger.info("device_unregistered", device_id=device_id)

        return {"success": True, "device_id": device_id}

    @app.get("/api/v1/devices/presence")
    async def get_presence(authorization: Optional[str] = Header(None)):
        """Get presence information for all devices.

        Returns:
            Presence information for all devices
        """
        manager = get_connection_manager()
        presence_data = manager.presence_tracker.get_all_presence()

        # Convert datetime to ISO format
        serializable_presence = {}
        for device_id, info in presence_data.items():
            serializable_presence[device_id] = {
                "device_id": info["device_id"],
                "status": info["status"],
                "connection_count": info["connection_count"],
                "connected_at": info["connected_at"].isoformat(),
                "last_seen_at": info["last_seen_at"].isoformat(),
            }

        return {
            "presence": serializable_presence,
            "online_count": len(manager.presence_tracker.get_online_devices()),
        }

    @app.get("/api/v1/devices/{device_id}/presence")
    async def get_device_presence(
        device_id: str, authorization: Optional[str] = Header(None)
    ):
        """Get presence information for a specific device.

        Args:
            device_id: Device ID

        Returns:
            Device presence information
        """
        manager = get_connection_manager()
        status = manager.presence_tracker.get_device_status(device_id)

        if not status:
            raise HTTPException(status_code=404, detail="Device presence not found")

        return {
            "device_id": status["device_id"],
            "status": status["status"],
            "connection_count": status["connection_count"],
            "connected_at": status["connected_at"].isoformat(),
            "last_seen_at": status["last_seen_at"].isoformat(),
        }

    return app


# For running with uvicorn
app = create_app()
