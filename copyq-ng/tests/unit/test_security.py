"""Unit tests for DataEncryption – key derivation, encrypt/decrypt round-trips,
state guards, and edge-case payloads."""

import pytest

from copyqng.security.encryption import DataEncryption


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------


@pytest.fixture
def encryption() -> DataEncryption:
    """A fresh DataEncryption instance for every test."""
    return DataEncryption()


# ---------------------------------------------------------------------------
# Key derivation
# ---------------------------------------------------------------------------


class TestDeriveKey:
    def test_derive_key_returns_key_and_salt(self, encryption: DataEncryption):
        """derive_key must return a (key, salt) pair that are both non-empty bytes."""
        key, salt = encryption.derive_key("password123")
        assert isinstance(key, bytes)
        assert isinstance(salt, bytes)
        assert len(key) > 0
        assert len(salt) > 0

    def test_derive_key_different_salts_produce_different_keys(self, encryption: DataEncryption):
        """Calling derive_key twice (different auto-generated salts) yields different keys."""
        key1, salt1 = encryption.derive_key("same_password")
        key2, salt2 = encryption.derive_key("same_password")
        # Salts should differ (random); therefore keys differ
        assert salt1 != salt2
        assert key1 != key2

    def test_derive_key_with_explicit_salt_is_deterministic(self, encryption: DataEncryption):
        """Providing the same salt twice produces the same key."""
        salt = b"fixed_salt_value"
        key1, _ = encryption.derive_key("password", salt=salt)
        key2, _ = encryption.derive_key("password", salt=salt)
        assert key1 == key2


# ---------------------------------------------------------------------------
# Encrypt / Decrypt round-trips
# ---------------------------------------------------------------------------


class TestEncryptDecrypt:
    def _initialise(self, enc: DataEncryption, password: str = "testpass") -> None:
        """Helper: initialise the encryption engine with a password."""
        enc.initialise(password)

    def test_encrypt_decrypt_roundtrip(self, encryption: DataEncryption):
        self._initialise(encryption)
        plaintext = "Hello, CopyQ-NG!"
        ciphertext = encryption.encrypt(plaintext)
        recovered = encryption.decrypt(ciphertext)
        assert recovered == plaintext

    def test_encrypt_produces_different_ciphertext_each_time(self, encryption: DataEncryption):
        """Fernet (or equivalent) is non-deterministic; two encryptions of the
        same plaintext must yield different ciphertexts."""
        self._initialise(encryption)
        ct1 = encryption.encrypt("same data")
        ct2 = encryption.encrypt("same data")
        assert ct1 != ct2
        # But both decrypt to the same value
        assert encryption.decrypt(ct1) == encryption.decrypt(ct2)

    def test_decrypt_wrong_key_raises(self):
        """Decrypting with a different key must raise an exception."""
        enc_a = DataEncryption()
        enc_a.initialise("password_a")
        ciphertext = enc_a.encrypt("secret")

        enc_b = DataEncryption()
        enc_b.initialise("password_b")
        with pytest.raises(Exception):
            enc_b.decrypt(ciphertext)

    def test_encrypt_empty_string(self, encryption: DataEncryption):
        self._initialise(encryption)
        ciphertext = encryption.encrypt("")
        assert encryption.decrypt(ciphertext) == ""

    def test_encrypt_unicode_content(self, encryption: DataEncryption):
        self._initialise(encryption)
        text = "こんにちは世界 🌍 Ünïcödé"
        assert encryption.decrypt(encryption.encrypt(text)) == text


# ---------------------------------------------------------------------------
# Initialisation / lock guards
# ---------------------------------------------------------------------------


class TestEncryptionState:
    def test_is_initialised_false_by_default(self, encryption: DataEncryption):
        assert encryption.is_initialised() is False

    def test_encrypt_raises_when_not_initialised(self, encryption: DataEncryption):
        with pytest.raises(Exception):
            encryption.encrypt("data")

    def test_decrypt_raises_when_not_initialised(self, encryption: DataEncryption):
        with pytest.raises(Exception):
            encryption.decrypt(b"data")

    def test_lock_clears_state(self, encryption: DataEncryption):
        encryption.initialise("pw")
        assert encryption.is_initialised() is True
        encryption.lock()
        assert encryption.is_initialised() is False

    def test_encrypt_after_lock_raises(self, encryption: DataEncryption):
        encryption.initialise("pw")
        encryption.lock()
        with pytest.raises(Exception):
            encryption.encrypt("after lock")
