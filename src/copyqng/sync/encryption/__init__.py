"""End-to-end encryption for cloud sync.

This module provides zero-knowledge encryption for synchronizing clipboard
data across devices. All encryption happens client-side; the server never
has access to plaintext data.
"""

from copyqng.sync.encryption.e2e_encryptor import E2EEncryptor, EncryptedPayload
from copyqng.sync.encryption.key_manager import KeyManager

__all__ = ["E2EEncryptor", "EncryptedPayload", "KeyManager"]
