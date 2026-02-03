"""End-to-end encryptor using AES-256-GCM.

This module provides authenticated encryption with AES-256-GCM (Galois/Counter Mode).
GCM provides both confidentiality and authenticity, protecting against tampering.

Zero-knowledge architecture: All encryption happens client-side. The server
never has access to encryption keys or plaintext data.
"""

import hashlib
import json
import secrets
from base64 import b64decode, b64encode
from dataclasses import dataclass
from typing import Optional

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class EncryptionError(Exception):
    """Raised when encryption or decryption fails."""

    pass


@dataclass
class EncryptedPayload:
    """Encrypted data with metadata.

    Attributes:
        ciphertext: Encrypted data (includes authentication tag)
        nonce: 96-bit nonce used for encryption (must be unique per message)
        checksum: SHA-256 checksum of ciphertext for integrity verification
    """

    ciphertext: bytes
    nonce: str  # Base64-encoded
    checksum: str  # SHA-256 hex digest

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "ciphertext": b64encode(self.ciphertext).decode("utf-8"),
            "nonce": self.nonce,
            "checksum": self.checksum,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "EncryptedPayload":
        """Create from dictionary after JSON deserialization."""
        return cls(
            ciphertext=b64decode(data["ciphertext"]),
            nonce=data["nonce"],
            checksum=data["checksum"],
        )

    def to_json(self) -> str:
        """Convert to JSON string."""
        return json.dumps(self.to_dict())

    @classmethod
    def from_json(cls, json_str: str) -> "EncryptedPayload":
        """Create from JSON string."""
        return cls.from_dict(json.loads(json_str))


class E2EEncryptor:
    """End-to-end encryptor using AES-256-GCM.

    Features:
    - AES-256 encryption in GCM mode (authenticated encryption)
    - 96-bit random nonces (never reused)
    - 128-bit authentication tags (prevents tampering)
    - SHA-256 checksums for additional integrity verification
    - Support for associated authenticated data (AAD)

    Example:
        >>> encryptor = E2EEncryptor(master_key)
        >>> payload = encryptor.encrypt(b"secret data")
        >>> plaintext = encryptor.decrypt(payload)
        >>> assert plaintext == b"secret data"
    """

    def __init__(self, master_key: bytes):
        """Initialize encryptor with master key.

        Args:
            master_key: 256-bit (32 byte) encryption key

        Raises:
            ValueError: If master_key is not 32 bytes
        """
        if len(master_key) != 32:
            raise ValueError(f"Master key must be 32 bytes, got {len(master_key)}")

        self.master_key = master_key
        self.aesgcm = AESGCM(master_key)

        logger.info("e2e_encryptor_initialized", key_length=len(master_key) * 8)

    def encrypt(
        self,
        data: bytes,
        associated_data: Optional[bytes] = None,
    ) -> EncryptedPayload:
        """Encrypt data with AES-256-GCM.

        Args:
            data: Plaintext data to encrypt
            associated_data: Optional additional authenticated data (not encrypted,
                           but authenticated). Useful for including metadata like
                           entity IDs, timestamps, etc.

        Returns:
            EncryptedPayload with ciphertext, nonce, and checksum

        Raises:
            EncryptionError: If encryption fails

        Note:
            The nonce (96 bits) is randomly generated for each encryption.
            Never reuse a nonce with the same key.
        """
        try:
            # Generate random 96-bit nonce (12 bytes)
            # GCM requires 96-bit nonces for optimal security
            nonce = secrets.token_bytes(12)

            # Encrypt with authenticated encryption
            # GCM mode provides both confidentiality and authenticity
            # The authentication tag (16 bytes) is appended to ciphertext
            ciphertext = self.aesgcm.encrypt(nonce, data, associated_data)

            # Calculate checksum of ciphertext for additional verification
            checksum = hashlib.sha256(ciphertext).hexdigest()

            logger.debug(
                "data_encrypted",
                data_size=len(data),
                ciphertext_size=len(ciphertext),
                has_aad=associated_data is not None,
            )

            return EncryptedPayload(
                ciphertext=ciphertext,
                nonce=b64encode(nonce).decode("utf-8"),
                checksum=checksum,
            )

        except Exception as e:
            logger.error("encryption_failed", error=str(e))
            raise EncryptionError(f"Encryption failed: {e}") from e

    def decrypt(
        self,
        payload: EncryptedPayload,
        associated_data: Optional[bytes] = None,
    ) -> bytes:
        """Decrypt data and verify integrity.

        Args:
            payload: EncryptedPayload with ciphertext, nonce, and checksum
            associated_data: Same associated data used during encryption (if any)

        Returns:
            Decrypted plaintext

        Raises:
            EncryptionError: If decryption fails or integrity check fails

        Note:
            This method verifies:
            1. Checksum (ensures ciphertext wasn't corrupted)
            2. Authentication tag (ensures ciphertext wasn't tampered with)
            3. Associated data (if provided, must match encryption)
        """
        try:
            # Verify checksum first (fast check for corruption)
            actual_checksum = hashlib.sha256(payload.ciphertext).hexdigest()
            if actual_checksum != payload.checksum:
                raise EncryptionError(
                    f"Checksum mismatch - data corrupted or tampered. "
                    f"Expected {payload.checksum}, got {actual_checksum}"
                )

            # Decode nonce from base64
            nonce = b64decode(payload.nonce)

            # Decrypt and verify authentication tag
            # This will raise InvalidTag exception if data was tampered with
            plaintext = self.aesgcm.decrypt(nonce, payload.ciphertext, associated_data)

            logger.debug(
                "data_decrypted",
                ciphertext_size=len(payload.ciphertext),
                plaintext_size=len(plaintext),
                has_aad=associated_data is not None,
            )

            return plaintext

        except Exception as e:
            logger.error("decryption_failed", error=str(e))
            if "InvalidTag" in str(type(e).__name__):
                raise EncryptionError(
                    "Decryption failed - authentication tag invalid. "
                    "Data may have been tampered with."
                ) from e
            raise EncryptionError(f"Decryption failed: {e}") from e

    def encrypt_text(
        self,
        text: str,
        associated_data: Optional[bytes] = None,
    ) -> EncryptedPayload:
        """Encrypt text (convenience method).

        Args:
            text: Plain text to encrypt
            associated_data: Optional associated authenticated data

        Returns:
            EncryptedPayload
        """
        return self.encrypt(text.encode("utf-8"), associated_data)

    def decrypt_text(
        self,
        payload: EncryptedPayload,
        associated_data: Optional[bytes] = None,
    ) -> str:
        """Decrypt to text (convenience method).

        Args:
            payload: EncryptedPayload
            associated_data: Optional associated authenticated data

        Returns:
            Decrypted text
        """
        plaintext_bytes = self.decrypt(payload, associated_data)
        return plaintext_bytes.decode("utf-8")
