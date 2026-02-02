"""Secure clipboard vault with master password protection."""
from __future__ import annotations
import base64
import hashlib
import json
import os
from pathlib import Path
import keyring
import structlog
from copyqng.app.settings import SecuritySettings
from copyqng.security.encryption import DataEncryption

logger = structlog.get_logger(__name__)

KEYRING_SERVICE = "copyq-ng-vault"
KEYRING_SALT_KEY = "vault_salt"
KEYRING_MASTER_HASH_KEY = "vault_master_hash"


class VaultLockError(Exception):
    """Raised when vault is locked and an operation requires it open."""


class VaultAuthError(Exception):
    """Raised on incorrect master password."""


class SecureVault:
    """Manages encrypted clipboard items behind a master password.

    Master password hash is stored in the system keyring.
    The salt for key derivation is also stored in the keyring.
    Data encryption uses Fernet via DataEncryption.
    """

    def __init__(self, security_settings: SecuritySettings) -> None:
        self._settings = security_settings
        self._encryption = DataEncryption()
        self._locked = True

    @property
    def is_locked(self) -> bool:
        """Whether the vault is currently locked."""
        return self._locked

    @property
    def is_enabled(self) -> bool:
        """Whether the vault feature is enabled in settings."""
        return self._settings.vault_enabled

    def setup_vault(self, master_password: str) -> None:
        """Initial setup: hash + salt -> keyring, initialise encryption."""
        salt = os.urandom(16)
        # Store salt
        keyring.set_password(KEYRING_SERVICE, KEYRING_SALT_KEY, base64.urlsafe_b64encode(salt).decode())
        # Store master password hash (PBKDF2)
        master_hash = self._derive_master_hash(master_password, salt)
        keyring.set_password(KEYRING_SERVICE, KEYRING_MASTER_HASH_KEY, master_hash)
        # Initialise encryption with the password + salt
        self._encryption.initialise(master_password, salt)
        self._locked = False
        logger.info("vault_setup_complete")

    def unlock(self, master_password: str) -> None:
        """Authenticate with master password and unlock the vault."""
        salt_b64 = keyring.get_password(KEYRING_SERVICE, KEYRING_SALT_KEY)
        stored_hash = keyring.get_password(KEYRING_SERVICE, KEYRING_MASTER_HASH_KEY)
        if salt_b64 is None or stored_hash is None:
            raise VaultAuthError("Vault not set up. Call setup_vault first.")
        salt = base64.urlsafe_b64decode(salt_b64.encode())
        computed_hash = self._derive_master_hash(master_password, salt)
        if computed_hash != stored_hash:
            raise VaultAuthError("Incorrect master password.")
        self._encryption.initialise(master_password, salt)
        self._locked = False
        logger.info("vault_unlocked")

    def lock(self) -> None:
        """Lock the vault and clear in-memory keys."""
        self._encryption.lock()
        self._locked = True
        logger.info("vault_locked")

    def encrypt_item(self, content: str) -> str:
        """Encrypt clipboard content. Raises VaultLockError if locked."""
        if self._locked:
            raise VaultLockError("Vault is locked.")
        return self._encryption.encrypt(content)

    def decrypt_item(self, ciphertext: str) -> str:
        """Decrypt clipboard content. Raises VaultLockError if locked."""
        if self._locked:
            raise VaultLockError("Vault is locked.")
        return self._encryption.decrypt(ciphertext)

    @staticmethod
    def _derive_master_hash(password: str, salt: bytes) -> str:
        """PBKDF2-SHA256 hash of the master password for verification."""
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 480_000)
        return base64.urlsafe_b64encode(dk).decode()

    def is_vault_setup(self) -> bool:
        """Check if vault has been set up (salt + hash in keyring)."""
        salt = keyring.get_password(KEYRING_SERVICE, KEYRING_SALT_KEY)
        return salt is not None

    def change_password(self, old_password: str, new_password: str) -> None:
        """Verify old password, then re-key with new password."""
        self.unlock(old_password)  # will raise VaultAuthError if wrong
        salt = os.urandom(16)
        keyring.set_password(KEYRING_SERVICE, KEYRING_SALT_KEY, base64.urlsafe_b64encode(salt).decode())
        master_hash = self._derive_master_hash(new_password, salt)
        keyring.set_password(KEYRING_SERVICE, KEYRING_MASTER_HASH_KEY, master_hash)
        self._encryption.initialise(new_password, salt)
        logger.info("vault_password_changed")
