"""Key management for sync encryption.

This module provides key derivation, generation, and secure storage for
encryption keys used in cloud synchronization.
"""

import secrets
from typing import Optional, Tuple

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class KeyManager:
    """Manages encryption keys for sync.

    Provides:
    - Key derivation from passwords (PBKDF2-HMAC-SHA256)
    - Device keypair generation (RSA 2048-bit)
    - Secure key storage via system keyring

    All key material is handled securely and never logged.
    """

    # Default PBKDF2 iterations (200k is recommended as of 2024)
    DEFAULT_ITERATIONS = 200_000

    @staticmethod
    def derive_sync_key(
        password: str,
        salt: bytes,
        iterations: int = DEFAULT_ITERATIONS,
    ) -> bytes:
        """Derive encryption key from user password using PBKDF2-HMAC-SHA256.

        Args:
            password: User's password/passphrase
            salt: Random salt (should be at least 16 bytes)
            iterations: Number of PBKDF2 iterations (default: 200,000)

        Returns:
            32-byte (256-bit) derived key suitable for AES-256

        Example:
            >>> salt = secrets.token_bytes(32)
            >>> key = KeyManager.derive_sync_key("my-password", salt)
            >>> len(key)
            32

        Note:
            The salt should be randomly generated once and stored.
            Never reuse salts across different users or keys.
        """
        if len(salt) < 16:
            raise ValueError(f"Salt must be at least 16 bytes, got {len(salt)}")

        if iterations < 100_000:
            logger.warning(
                "pbkdf2_low_iterations",
                iterations=iterations,
                recommended=KeyManager.DEFAULT_ITERATIONS,
            )

        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,  # 256 bits for AES-256
            salt=salt,
            iterations=iterations,
        )

        key = kdf.derive(password.encode("utf-8"))

        logger.info(
            "sync_key_derived",
            salt_length=len(salt),
            iterations=iterations,
            key_length=len(key) * 8,
        )

        return key

    @staticmethod
    def generate_device_keypair() -> Tuple[bytes, bytes]:
        """Generate RSA 2048-bit keypair for device authentication.

        Returns:
            Tuple of (private_key_pem, public_key_pem)

        Example:
            >>> private_key, public_key = KeyManager.generate_device_keypair()
            >>> assert b"BEGIN PRIVATE KEY" in private_key
            >>> assert b"BEGIN PUBLIC KEY" in public_key

        Note:
            The private key is NOT encrypted. Store it securely using
            the system keyring or another secure storage mechanism.
        """
        # Generate RSA 2048-bit key pair
        private_key = rsa.generate_private_key(
            public_exponent=65537,  # Standard public exponent
            key_size=2048,
        )

        # Extract public key
        public_key = private_key.public_key()

        # Serialize private key to PEM format (unencrypted)
        private_pem = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )

        # Serialize public key to PEM format
        public_pem = public_key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )

        logger.info(
            "device_keypair_generated",
            key_size=2048,
            private_key_length=len(private_pem),
            public_key_length=len(public_pem),
        )

        return private_pem, public_pem

    @staticmethod
    def generate_random_key() -> bytes:
        """Generate cryptographically secure random 256-bit key.

        Returns:
            32-byte random key suitable for AES-256

        Example:
            >>> key1 = KeyManager.generate_random_key()
            >>> key2 = KeyManager.generate_random_key()
            >>> assert key1 != key2  # Keys should be unique
            >>> assert len(key1) == 32
        """
        key = secrets.token_bytes(32)

        logger.info("random_key_generated", key_length=len(key) * 8)

        return key

    @staticmethod
    def generate_salt(length: int = 32) -> bytes:
        """Generate cryptographically secure random salt.

        Args:
            length: Salt length in bytes (default: 32)

        Returns:
            Random salt

        Example:
            >>> salt = KeyManager.generate_salt()
            >>> len(salt)
            32
        """
        if length < 16:
            raise ValueError(f"Salt must be at least 16 bytes, got {length}")

        salt = secrets.token_bytes(length)

        logger.debug("salt_generated", salt_length=length)

        return salt

    @staticmethod
    def store_key(service: str, account: str, key: bytes) -> None:
        """Store key securely in system keyring.

        Args:
            service: Service name (e.g., "copyqng-sync")
            account: Account/key identifier (e.g., device ID)
            key: Key material to store

        Raises:
            ImportError: If keyring package is not available
            keyring.errors.KeyringError: If storage fails

        Example:
            >>> key = KeyManager.generate_random_key()
            >>> KeyManager.store_key("copyqng-sync", "device-001", key)
        """
        try:
            import keyring
            from base64 import b64encode

            # Store as base64-encoded string
            encoded_key = b64encode(key).decode("utf-8")
            keyring.set_password(service, account, encoded_key)

            logger.info("key_stored", service=service, account=account)

        except ImportError:
            logger.error("keyring_not_available")
            raise ImportError(
                "keyring package required for secure key storage. "
                "Install with: pip install keyring"
            )

    @staticmethod
    def retrieve_key(service: str, account: str) -> Optional[bytes]:
        """Retrieve key from system keyring.

        Args:
            service: Service name
            account: Account/key identifier

        Returns:
            Key material, or None if not found

        Raises:
            ImportError: If keyring package is not available

        Example:
            >>> key = KeyManager.retrieve_key("copyqng-sync", "device-001")
            >>> if key:
            ...     print(f"Retrieved key: {len(key)} bytes")
        """
        try:
            import keyring
            from base64 import b64decode

            encoded_key = keyring.get_password(service, account)

            if encoded_key is None:
                logger.debug("key_not_found", service=service, account=account)
                return None

            # Decode from base64
            key = b64decode(encoded_key)

            logger.info("key_retrieved", service=service, account=account)

            return key

        except ImportError:
            logger.error("keyring_not_available")
            raise ImportError(
                "keyring package required for secure key storage. "
                "Install with: pip install keyring"
            )

    @staticmethod
    def delete_key(service: str, account: str) -> None:
        """Delete key from system keyring.

        Args:
            service: Service name
            account: Account/key identifier

        Raises:
            ImportError: If keyring package is not available

        Example:
            >>> KeyManager.delete_key("copyqng-sync", "device-001")
        """
        try:
            import keyring

            keyring.delete_password(service, account)

            logger.info("key_deleted", service=service, account=account)

        except ImportError:
            logger.error("keyring_not_available")
            raise ImportError(
                "keyring package required for secure key storage. "
                "Install with: pip install keyring"
            )
