"""Checksum validation for data integrity.

This module provides SHA-256 checksums for verifying data integrity
during synchronization operations.
"""

import hashlib
import json
from typing import Any, Union

from copyqng.storage.models import ClipboardItem, Tab
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class ChecksumValidator:
    """Validates data integrity using SHA-256 checksums.

    Checksums are used to:
    - Detect data corruption during transmission
    - Verify data integrity after storage
    - Detect tampering (in combination with authenticated encryption)

    Example:
        >>> data = b"some important data"
        >>> checksum = ChecksumValidator.calculate_checksum(data)
        >>> assert ChecksumValidator.verify_checksum(data, checksum)
    """

    @staticmethod
    def calculate_checksum(data: bytes) -> str:
        """Calculate SHA-256 checksum of data.

        Args:
            data: Data to checksum

        Returns:
            Hex-encoded SHA-256 digest (64 characters)

        Example:
            >>> ChecksumValidator.calculate_checksum(b"hello")
            '2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824'
        """
        checksum = hashlib.sha256(data).hexdigest()

        logger.debug("checksum_calculated", data_size=len(data), checksum=checksum[:16] + "...")

        return checksum

    @staticmethod
    def verify_checksum(data: bytes, expected_checksum: str) -> bool:
        """Verify data matches expected checksum.

        Args:
            data: Data to verify
            expected_checksum: Expected SHA-256 checksum (hex)

        Returns:
            True if checksum matches, False otherwise

        Example:
            >>> data = b"hello world"
            >>> checksum = ChecksumValidator.calculate_checksum(data)
            >>> ChecksumValidator.verify_checksum(data, checksum)
            True
            >>> ChecksumValidator.verify_checksum(b"tampered", checksum)
            False
        """
        actual = ChecksumValidator.calculate_checksum(data)
        matches = actual == expected_checksum

        if not matches:
            logger.warning(
                "checksum_mismatch",
                expected=expected_checksum[:16] + "...",
                actual=actual[:16] + "...",
            )
        else:
            logger.debug("checksum_verified")

        return matches

    @staticmethod
    def calculate_entity_checksum(entity: Union[Tab, ClipboardItem]) -> str:
        """Calculate checksum for entire entity (excluding sync metadata).

        Args:
            entity: Tab or ClipboardItem instance

        Returns:
            SHA-256 checksum of entity data

        Note:
            Sync-related fields (sync_status, sync_version, etc.) are excluded
            from the checksum so it remains stable across sync operations.

        Example:
            >>> tab = Tab(name="clipboard", icon="clipboard", max_items=200)
            >>> checksum = ChecksumValidator.calculate_entity_checksum(tab)
        """
        # Extract relevant fields (excluding sync metadata)
        if isinstance(entity, Tab):
            data = {
                "type": "tab",
                "id": entity.id,
                "name": entity.name,
                "icon": entity.icon,
                "max_items": entity.max_items,
                "store_items": entity.store_items,
                # Timestamps
                "created_at": entity.created_at.isoformat() if entity.created_at else None,
                "updated_at": entity.updated_at.isoformat() if entity.updated_at else None,
            }
        elif isinstance(entity, ClipboardItem):
            data = {
                "type": "item",
                "id": entity.id,
                "tab_id": entity.tab_id,
                "content_hash": entity.content_hash,
                "is_pinned": entity.is_pinned,
                "is_favorite": entity.is_favorite,
                "source_app": entity.source_app,
                "source_window_title": entity.source_window_title,
                # Timestamps
                "created_at": entity.created_at.isoformat() if entity.created_at else None,
                "accessed_at": entity.accessed_at.isoformat() if entity.accessed_at else None,
            }
        else:
            raise ValueError(f"Unsupported entity type: {type(entity)}")

        # Serialize to JSON with sorted keys for deterministic output
        json_str = json.dumps(data, sort_keys=True)
        checksum = hashlib.sha256(json_str.encode()).hexdigest()

        logger.debug(
            "entity_checksum_calculated",
            entity_type=type(entity).__name__,
            entity_id=entity.id,
            checksum=checksum[:16] + "...",
        )

        return checksum

    @staticmethod
    def calculate_dict_checksum(data: dict[str, Any]) -> str:
        """Calculate checksum of dictionary data.

        Args:
            data: Dictionary to checksum

        Returns:
            SHA-256 checksum

        Note:
            Keys are sorted for deterministic output.

        Example:
            >>> data = {"name": "test", "value": 123}
            >>> ChecksumValidator.calculate_dict_checksum(data)
            '...'
        """
        # Serialize to JSON with sorted keys
        json_str = json.dumps(data, sort_keys=True)
        checksum = hashlib.sha256(json_str.encode()).hexdigest()

        logger.debug("dict_checksum_calculated", checksum=checksum[:16] + "...")

        return checksum

    @staticmethod
    def calculate_file_checksum(file_path: str) -> str:
        """Calculate checksum of file contents.

        Args:
            file_path: Path to file

        Returns:
            SHA-256 checksum

        Raises:
            FileNotFoundError: If file doesn't exist
            IOError: If file can't be read

        Example:
            >>> checksum = ChecksumValidator.calculate_file_checksum("/path/to/file.txt")
        """
        sha256 = hashlib.sha256()

        # Read file in chunks to handle large files efficiently
        with open(file_path, "rb") as f:
            while True:
                chunk = f.read(65536)  # 64KB chunks
                if not chunk:
                    break
                sha256.update(chunk)

        checksum = sha256.hexdigest()

        logger.debug("file_checksum_calculated", file_path=file_path, checksum=checksum[:16] + "...")

        return checksum
