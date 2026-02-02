"""Secure vault for encrypting sensitive clipboard items.

This module provides:
- AES-256-GCM encryption
- PBKDF2 key derivation
- System keychain integration
- Master password management
"""

import base64
import hashlib
import secrets
from typing import Optional

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

import keyring

from copyqng.config.settings import get_settings
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)

KEYRING_SERVICE = "copyqng"
KEYRING_USERNAME = "master_password"
SALT_SIZE = 32
NONCE_SIZE = 12
KEY_SIZE = 32  # 256 bits


class VaultError(Exception):
    """Vault-related errors."""

    pass


class Vault:
    """Secure vault for encrypting sensitive data."""

    def __init__(self) -> None:
        """Initialize vault."""
        self.settings = get_settings()
        self._unlocked = False
        self._key: Optional[bytes] = None

    def setup(self, password: str) -> None:
        """Set up vault with a new master password.

        Args:
            password: Master password

        Raises:
            VaultError: If setup fails
        """
        if not password:
            raise VaultError("Password cannot be empty")

        try:
            # Store password hash in keyring
            password_hash = self._hash_password(password)
            keyring.set_password(KEYRING_SERVICE, KEYRING_USERNAME, password_hash)

            logger.info("vault_setup_complete")

        except Exception as e:
            logger.error("vault_setup_failed", error=str(e))
            raise VaultError(f"Failed to set up vault: {e}")

    def unlock(self, password: str) -> bool:
        """Unlock vault with master password.

        Args:
            password: Master password

        Returns:
            True if unlocked successfully, False otherwise
        """
        try:
            # Verify password
            stored_hash = keyring.get_password(KEYRING_SERVICE, KEYRING_USERNAME)

            if not stored_hash:
                logger.warning("vault_not_setup")
                return False

            password_hash = self._hash_password(password)

            if password_hash != stored_hash:
                logger.warning("vault_unlock_failed_wrong_password")
                return False

            # Derive encryption key from password
            self._key = self._derive_key(password)
            self._unlocked = True

            logger.info("vault_unlocked")
            return True

        except Exception as e:
            logger.error("vault_unlock_failed", error=str(e))
            return False

    def lock(self) -> None:
        """Lock the vault."""
        self._key = None
        self._unlocked = False
        logger.info("vault_locked")

    def is_unlocked(self) -> bool:
        """Check if vault is unlocked.

        Returns:
            True if unlocked, False otherwise
        """
        return self._unlocked

    def encrypt(self, data: bytes) -> bytes:
        """Encrypt data.

        Args:
            data: Data to encrypt

        Returns:
            Encrypted data with nonce prepended

        Raises:
            VaultError: If vault is locked or encryption fails
        """
        if not self._unlocked or not self._key:
            raise VaultError("Vault is locked")

        try:
            # Generate random nonce
            nonce = secrets.token_bytes(NONCE_SIZE)

            # Encrypt
            aesgcm = AESGCM(self._key)
            ciphertext = aesgcm.encrypt(nonce, data, None)

            # Prepend nonce to ciphertext
            encrypted = nonce + ciphertext

            logger.debug("data_encrypted", size=len(data))
            return encrypted

        except Exception as e:
            logger.error("encryption_failed", error=str(e))
            raise VaultError(f"Encryption failed: {e}")

    def decrypt(self, encrypted_data: bytes) -> bytes:
        """Decrypt data.

        Args:
            encrypted_data: Encrypted data with nonce prepended

        Returns:
            Decrypted data

        Raises:
            VaultError: If vault is locked or decryption fails
        """
        if not self._unlocked or not self._key:
            raise VaultError("Vault is locked")

        try:
            # Extract nonce
            nonce = encrypted_data[:NONCE_SIZE]
            ciphertext = encrypted_data[NONCE_SIZE:]

            # Decrypt
            aesgcm = AESGCM(self._key)
            plaintext = aesgcm.decrypt(nonce, ciphertext, None)

            logger.debug("data_decrypted", size=len(plaintext))
            return plaintext

        except Exception as e:
            logger.error("decryption_failed", error=str(e))
            raise VaultError(f"Decryption failed: {e}")

    def change_password(self, old_password: str, new_password: str) -> bool:
        """Change master password.

        Args:
            old_password: Current password
            new_password: New password

        Returns:
            True if changed successfully, False otherwise
        """
        # Verify old password
        if not self.unlock(old_password):
            return False

        try:
            # Store new password hash
            new_hash = self._hash_password(new_password)
            keyring.set_password(KEYRING_SERVICE, KEYRING_USERNAME, new_hash)

            # Re-derive key with new password
            self._key = self._derive_key(new_password)

            logger.info("vault_password_changed")
            return True

        except Exception as e:
            logger.error("password_change_failed", error=str(e))
            return False

    def is_setup(self) -> bool:
        """Check if vault is set up.

        Returns:
            True if vault has a master password, False otherwise
        """
        try:
            stored_hash = keyring.get_password(KEYRING_SERVICE, KEYRING_USERNAME)
            return stored_hash is not None
        except Exception:
            return False

    def _hash_password(self, password: str) -> str:
        """Hash password for storage.

        Args:
            password: Password to hash

        Returns:
            Base64-encoded hash
        """
        # Use SHA-256 for password hash storage
        hash_obj = hashlib.sha256(password.encode("utf-8"))
        return base64.b64encode(hash_obj.digest()).decode("ascii")

    def _derive_key(self, password: str, salt: Optional[bytes] = None) -> bytes:
        """Derive encryption key from password using PBKDF2.

        Args:
            password: Password
            salt: Salt (generated if None)

        Returns:
            Derived key
        """
        if salt is None:
            # Use a static salt (in production, this should be stored securely)
            # For simplicity, we derive it from service name
            salt = hashlib.sha256(KEYRING_SERVICE.encode()).digest()

        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=KEY_SIZE,
            salt=salt,
            iterations=self.settings.key_derivation_iterations,
        )

        key = kdf.derive(password.encode("utf-8"))
        return key


# Global vault instance
_vault: Optional[Vault] = None


def get_vault() -> Vault:
    """Get global vault instance.

    Returns:
        Vault instance
    """
    global _vault
    if _vault is None:
        _vault = Vault()
    return _vault
