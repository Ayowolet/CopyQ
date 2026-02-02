"""Unit tests for SecureVault.  keyring is mocked throughout so no real
credential store is touched."""

import pytest
from unittest.mock import patch, MagicMock

from copyqng.security.vault import SecureVault, VaultLockError, VaultAuthError


# ---------------------------------------------------------------------------
# keyring mock helpers
# ---------------------------------------------------------------------------

# Simulate an in-memory keyring store so set / get are coherent across a
# single test.
_KEYRING_STORE: dict[str, str | None] = {}

KEYRING_MODULE = "copyqng.security.vault.keyring"


def _mock_set_password(service, username, password):
    _KEYRING_STORE[f"{service}:{username}"] = password


def _mock_get_password(service, username):
    return _KEYRING_STORE.get(f"{service}:{username}")


@pytest.fixture(autouse=True)
def _reset_keyring_store():
    _KEYRING_STORE.clear()
    yield
    _KEYRING_STORE.clear()


@pytest.fixture
def vault() -> SecureVault:
    with patch(f"{KEYRING_MODULE}.set_password", side_effect=_mock_set_password), \
         patch(f"{KEYRING_MODULE}.get_password", side_effect=_mock_get_password):
        yield SecureVault()


# ---------------------------------------------------------------------------
# Setup & unlock
# ---------------------------------------------------------------------------


class TestVaultSetupAndUnlock:
    def test_vault_setup_and_unlock(self):
        with patch(f"{KEYRING_MODULE}.set_password", side_effect=_mock_set_password), \
             patch(f"{KEYRING_MODULE}.get_password", side_effect=_mock_get_password):
            v = SecureVault()
            v.setup("my_secret_password")
            v.lock()
            v.unlock("my_secret_password")
            assert v.is_unlocked() is True

    def test_vault_unlock_wrong_password_raises(self):
        with patch(f"{KEYRING_MODULE}.set_password", side_effect=_mock_set_password), \
             patch(f"{KEYRING_MODULE}.get_password", side_effect=_mock_get_password):
            v = SecureVault()
            v.setup("correct_password")
            v.lock()
            with pytest.raises(VaultAuthError):
                v.unlock("wrong_password")


# ---------------------------------------------------------------------------
# Encrypt / Decrypt
# ---------------------------------------------------------------------------


class TestVaultEncryptDecrypt:
    def test_vault_encrypt_decrypt_roundtrip(self):
        with patch(f"{KEYRING_MODULE}.set_password", side_effect=_mock_set_password), \
             patch(f"{KEYRING_MODULE}.get_password", side_effect=_mock_get_password):
            v = SecureVault()
            v.setup("pw")
            plaintext = "super secret clipboard content"
            ciphertext = v.encrypt(plaintext)
            assert ciphertext != plaintext
            recovered = v.decrypt(ciphertext)
            assert recovered == plaintext

    def test_vault_encrypt_when_locked_raises(self):
        with patch(f"{KEYRING_MODULE}.set_password", side_effect=_mock_set_password), \
             patch(f"{KEYRING_MODULE}.get_password", side_effect=_mock_get_password):
            v = SecureVault()
            v.setup("pw")
            v.lock()
            with pytest.raises(VaultLockError):
                v.encrypt("data")

    def test_vault_lock_then_encrypt_raises(self):
        with patch(f"{KEYRING_MODULE}.set_password", side_effect=_mock_set_password), \
             patch(f"{KEYRING_MODULE}.get_password", side_effect=_mock_get_password):
            v = SecureVault()
            v.setup("pw")
            # Explicitly lock
            v.lock()
            with pytest.raises(VaultLockError):
                v.encrypt("after explicit lock")


# ---------------------------------------------------------------------------
# Initial state
# ---------------------------------------------------------------------------


class TestVaultInitialState:
    def test_vault_is_vault_setup_false_initially(self):
        """When keyring returns None (no stored master key) the vault reports
        not-yet-set-up."""
        with patch(f"{KEYRING_MODULE}.set_password", side_effect=_mock_set_password), \
             patch(f"{KEYRING_MODULE}.get_password", return_value=None):
            v = SecureVault()
            assert v.is_vault_setup() is False


# ---------------------------------------------------------------------------
# Password change
# ---------------------------------------------------------------------------


class TestVaultChangePassword:
    def test_vault_change_password(self):
        with patch(f"{KEYRING_MODULE}.set_password", side_effect=_mock_set_password), \
             patch(f"{KEYRING_MODULE}.get_password", side_effect=_mock_get_password):
            v = SecureVault()
            v.setup("original_pw")
            # Encrypt something under original password
            ct = v.encrypt("data")

            # Change password
            v.change_password("original_pw", "new_pw")
            v.lock()

            # Unlock with NEW password must work
            v.unlock("new_pw")
            assert v.is_unlocked() is True

            # Old password must now be rejected
            v.lock()
            with pytest.raises(VaultAuthError):
                v.unlock("original_pw")
