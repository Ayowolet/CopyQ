"""Data encryption/decryption using Fernet (AES-256-CBC + HMAC)."""
from __future__ import annotations
import base64
import hashlib
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
import structlog

logger = structlog.get_logger(__name__)


class DataEncryption:
    """Provides encrypt/decrypt with a master password-derived key."""

    def __init__(self) -> None:
        self._fernet: Fernet | None = None
        self._key: bytes | None = None

    def derive_key(self, password: str, salt: bytes | None = None) -> tuple[bytes, bytes]:
        """Derive a Fernet key from a password using PBKDF2-SHA256.

        Returns (key, salt). If salt is None, generates 16 random bytes.
        """
        if salt is None:
            import os
            salt = os.urandom(16)
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=480_000,  # OWASP 2023 minimum
        )
        key = base64.urlsafe_b64encode(kdf.derive(password.encode("utf-8")))
        return key, salt

    def initialise(self, password: str, salt: bytes | None = None) -> bytes:
        """Initialise the Fernet cipher from a password. Returns the salt (for storage)."""
        key, actual_salt = self.derive_key(password, salt)
        self._key = key
        self._fernet = Fernet(key)
        logger.info("encryption_initialised")
        return actual_salt

    @property
    def is_initialised(self) -> bool:
        """Whether the cipher has been initialised with a key."""
        return self._fernet is not None

    def encrypt(self, plaintext: str) -> str:
        """Encrypt a string. Returns base64-encoded ciphertext."""
        if self._fernet is None:
            raise RuntimeError("Encryption not initialised. Call initialise() first.")
        token = self._fernet.encrypt(plaintext.encode("utf-8"))
        return base64.urlsafe_b64encode(token).decode("ascii")

    def decrypt(self, ciphertext: str) -> str:
        """Decrypt a base64-encoded ciphertext string."""
        if self._fernet is None:
            raise RuntimeError("Encryption not initialised.")
        try:
            token = base64.urlsafe_b64decode(ciphertext.encode("ascii"))
            return self._fernet.decrypt(token).decode("utf-8")
        except (InvalidToken, Exception) as e:
            logger.error("decryption_failed", error=str(e))
            raise

    def lock(self) -> None:
        """Clear the in-memory key (require re-authentication)."""
        self._fernet = None
        self._key = None
        logger.info("encryption_locked")
