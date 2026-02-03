"""Sync client implementation."""

import httpx

from copyqng.sync.encryption import E2EEncryptor
from copyqng.sync.throttle import RateLimiter
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class SyncClient:
    """Client for syncing with FastAPI server.

    Handles:
    - Device registration
    - Push/pull encrypted data
    - Rate limiting
    - Error handling
    """

    def __init__(
        self,
        server_url: str,
        encryptor: E2EEncryptor,
        rate_limiter: RateLimiter = None,
        timeout: float = 30.0,
    ):
        """Initialize sync client.

        Args:
            server_url: Sync server URL
            encryptor: E2E encryptor for data
            rate_limiter: Optional rate limiter
            timeout: Request timeout in seconds
        """
        self.server_url = server_url.rstrip("/")
        self.encryptor = encryptor
        self.rate_limiter = rate_limiter
        self.timeout = timeout
        self.device_id = None

        logger.info("sync_client_initialized", server_url=server_url)

    async def register_device(
        self, device_name: str, device_type: str, public_key: str
    ) -> str:
        """Register device with server.

        Args:
            device_name: Device name
            device_type: Device type (desktop, mobile, etc.)
            public_key: Public key for device auth

        Returns:
            Device ID

        Example:
            >>> client = SyncClient(server_url, encryptor)
            >>> device_id = await client.register_device("My Laptop", "desktop", public_key)
        """
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.server_url}/api/v1/devices/register",
                json={
                    "device_name": device_name,
                    "device_type": device_type,
                    "public_key": public_key,
                },
            )
            response.raise_for_status()

            data = response.json()
            self.device_id = data["device_id"]

            logger.info(
                "device_registered",
                device_id=self.device_id,
                device_name=device_name,
            )

            return self.device_id

    async def push(
        self,
        entity_type: str,
        entity_id: str,
        operation: str,
        data: bytes,
        vector_clock: str,
    ) -> dict:
        """Push encrypted data to server.

        Args:
            entity_type: Type (tab, clipboard_item)
            entity_id: Entity UUID
            operation: Operation (create, update, delete)
            data: Plaintext data to encrypt and push
            vector_clock: JSON vector clock

        Returns:
            Server response

        Example:
            >>> response = await client.push(
            ...     "clipboard_item",
            ...     "item-uuid",
            ...     "update",
            ...     b"clipboard content",
            ...     '{"device_a": 1}'
            ... )
        """
        if not self.device_id:
            raise ValueError("Device not registered")

        # Encrypt data
        encrypted = self.encryptor.encrypt(data)
        encrypted_json = encrypted.to_json()

        # Apply rate limiting
        if self.rate_limiter:
            await self.rate_limiter.limit_upload(len(encrypted_json))

        # Push to server
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.server_url}/api/v1/sync/push",
                json={
                    "entity_type": entity_type,
                    "entity_id": entity_id,
                    "operation": operation,
                    "encrypted_data": encrypted_json,
                    "checksum": encrypted.checksum,
                    "vector_clock": vector_clock,
                    "device_id": self.device_id,
                },
            )
            response.raise_for_status()

            result = response.json()

            logger.info(
                "sync_pushed",
                entity_type=entity_type,
                entity_id=entity_id,
                conflict=result.get("conflict", False),
            )

            return result

    async def pull(self, entity_type: str, since_version: int = 0) -> list[dict]:
        """Pull encrypted data from server.

        Args:
            entity_type: Type to pull (tab, clipboard_item)
            since_version: Only get items since this version

        Returns:
            List of encrypted items

        Example:
            >>> items = await client.pull("clipboard_item", since_version=10)
            >>> for item in items:
            ...     decrypted = client.decrypt(item["encrypted_data"])
        """
        if not self.device_id:
            raise ValueError("Device not registered")

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.server_url}/api/v1/sync/pull",
                json={
                    "entity_type": entity_type,
                    "since_version": since_version,
                    "device_id": self.device_id,
                },
            )
            response.raise_for_status()

            data = response.json()

            # Apply rate limiting
            if self.rate_limiter:
                total_bytes = sum(len(str(item)) for item in data["items"])
                await self.rate_limiter.limit_download(total_bytes)

            logger.info(
                "sync_pulled",
                entity_type=entity_type,
                items_count=len(data["items"]),
                latest_version=data["latest_version"],
            )

            return data["items"]

    def decrypt(self, encrypted_json: str) -> bytes:
        """Decrypt data received from server.

        Args:
            encrypted_json: JSON-encoded encrypted payload

        Returns:
            Decrypted plaintext bytes
        """
        from copyqng.sync.encryption import EncryptedPayload

        payload = EncryptedPayload.from_json(encrypted_json)
        return self.encryptor.decrypt(payload)

    async def health_check(self) -> bool:
        """Check if server is reachable.

        Returns:
            True if server is healthy
        """
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(f"{self.server_url}/health")
                return response.status_code == 200
        except Exception as e:
            logger.warning("health_check_failed", error=str(e))
            return False
