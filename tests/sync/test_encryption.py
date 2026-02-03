"""Tests for encryption layer (Phase 2).

This module tests:
- E2EEncryptor with AES-256-GCM
- KeyManager for key derivation and generation
- ChecksumValidator for integrity verification
"""

import json
import secrets

import pytest

from copyqng.sync.encryption import E2EEncryptor, EncryptedPayload, KeyManager
from copyqng.sync.encryption.e2e_encryptor import EncryptionError
from copyqng.sync.verification import ChecksumValidator


class TestE2EEncryptor:
    """Test end-to-end encryption with AES-256-GCM."""

    def test_encrypt_decrypt_roundtrip(self):
        """Test encryption and decryption roundtrip."""
        # Generate random key
        key = KeyManager.generate_random_key()
        encryptor = E2EEncryptor(key)

        # Test data
        plaintext = b"This is secret data that should be encrypted"

        # Encrypt
        payload = encryptor.encrypt(plaintext)

        # Verify payload structure
        assert isinstance(payload, EncryptedPayload)
        assert len(payload.ciphertext) > len(plaintext)  # Includes auth tag
        assert len(payload.nonce) > 0
        assert len(payload.checksum) == 64  # SHA-256 hex

        # Decrypt
        decrypted = encryptor.decrypt(payload)

        # Verify
        assert decrypted == plaintext

    def test_encrypt_text_convenience_method(self):
        """Test text encryption convenience method."""
        key = KeyManager.generate_random_key()
        encryptor = E2EEncryptor(key)

        text = "Hello, World!"
        payload = encryptor.encrypt_text(text)
        decrypted = encryptor.decrypt_text(payload)

        assert decrypted == text

    def test_encrypt_with_associated_data(self):
        """Test encryption with associated authenticated data."""
        key = KeyManager.generate_random_key()
        encryptor = E2EEncryptor(key)

        plaintext = b"secret data"
        aad = b"metadata: user-123, timestamp: 2024-01-01"

        # Encrypt with AAD
        payload = encryptor.encrypt(plaintext, aad)

        # Decrypt with correct AAD - should work
        decrypted = encryptor.decrypt(payload, aad)
        assert decrypted == plaintext

        # Decrypt with wrong AAD - should fail
        wrong_aad = b"metadata: user-456, timestamp: 2024-01-02"
        with pytest.raises(EncryptionError):
            encryptor.decrypt(payload, wrong_aad)

    def test_checksum_validation(self):
        """Test checksum verification during decryption."""
        key = KeyManager.generate_random_key()
        encryptor = E2EEncryptor(key)

        plaintext = b"important data"
        payload = encryptor.encrypt(plaintext)

        # Tamper with ciphertext (corrupt data)
        tampered_payload = EncryptedPayload(
            ciphertext=payload.ciphertext[:-1] + b"X",  # Change last byte
            nonce=payload.nonce,
            checksum=payload.checksum,
        )

        # Should detect checksum mismatch
        with pytest.raises(EncryptionError, match="Checksum mismatch"):
            encryptor.decrypt(tampered_payload)

    def test_authentication_tag_verification(self):
        """Test authentication tag prevents tampering."""
        key = KeyManager.generate_random_key()
        encryptor = E2EEncryptor(key)

        plaintext = b"authenticated data"
        payload = encryptor.encrypt(plaintext)

        # Tamper with ciphertext and fix checksum
        tampered_ciphertext = payload.ciphertext[:-1] + b"X"
        tampered_payload = EncryptedPayload(
            ciphertext=tampered_ciphertext,
            nonce=payload.nonce,
            checksum=ChecksumValidator.calculate_checksum(tampered_ciphertext),
        )

        # Should detect authentication tag mismatch
        with pytest.raises(EncryptionError, match="authentication tag|tampered"):
            encryptor.decrypt(tampered_payload)

    def test_nonce_uniqueness(self):
        """Test that each encryption uses a unique nonce."""
        key = KeyManager.generate_random_key()
        encryptor = E2EEncryptor(key)

        plaintext = b"same data encrypted multiple times"

        # Encrypt same data multiple times
        payloads = [encryptor.encrypt(plaintext) for _ in range(10)]

        # All nonces should be unique
        nonces = [p.nonce for p in payloads]
        assert len(set(nonces)) == 10

        # All ciphertexts should be different (due to different nonces)
        ciphertexts = [p.ciphertext for p in payloads]
        assert len(set(ciphertexts)) == 10

    def test_invalid_key_length(self):
        """Test that invalid key length is rejected."""
        # Too short
        with pytest.raises(ValueError, match="32 bytes"):
            E2EEncryptor(b"short key")

        # Too long
        with pytest.raises(ValueError, match="32 bytes"):
            E2EEncryptor(b"this key is way too long for AES-256" * 2)

    def test_empty_data_encryption(self):
        """Test encryption of empty data."""
        key = KeyManager.generate_random_key()
        encryptor = E2EEncryptor(key)

        payload = encryptor.encrypt(b"")
        decrypted = encryptor.decrypt(payload)

        assert decrypted == b""

    def test_large_data_encryption(self):
        """Test encryption of large data."""
        key = KeyManager.generate_random_key()
        encryptor = E2EEncryptor(key)

        # 1 MB of data
        large_data = secrets.token_bytes(1024 * 1024)

        payload = encryptor.encrypt(large_data)
        decrypted = encryptor.decrypt(payload)

        assert decrypted == large_data

    def test_payload_serialization(self):
        """Test EncryptedPayload to/from dict."""
        key = KeyManager.generate_random_key()
        encryptor = E2EEncryptor(key)

        plaintext = b"test data"
        payload = encryptor.encrypt(plaintext)

        # Serialize to dict (for JSON)
        payload_dict = payload.to_dict()
        assert "ciphertext" in payload_dict
        assert "nonce" in payload_dict
        assert "checksum" in payload_dict

        # Deserialize from dict
        restored_payload = EncryptedPayload.from_dict(payload_dict)

        # Should be able to decrypt
        decrypted = encryptor.decrypt(restored_payload)
        assert decrypted == plaintext

    def test_json_serialization(self):
        """Test that payload can be JSON serialized."""
        key = KeyManager.generate_random_key()
        encryptor = E2EEncryptor(key)

        plaintext = b"json test data"
        payload = encryptor.encrypt(plaintext)

        # Serialize to JSON
        json_str = json.dumps(payload.to_dict())

        # Deserialize from JSON
        payload_dict = json.loads(json_str)
        restored_payload = EncryptedPayload.from_dict(payload_dict)

        # Decrypt
        decrypted = encryptor.decrypt(restored_payload)
        assert decrypted == plaintext


class TestKeyManager:
    """Test key management functionality."""

    def test_derive_sync_key(self):
        """Test key derivation from password."""
        password = "my-secure-password"
        salt = KeyManager.generate_salt()

        key = KeyManager.derive_sync_key(password, salt)

        # Should be 32 bytes (256 bits)
        assert len(key) == 32

        # Same password + salt should produce same key
        key2 = KeyManager.derive_sync_key(password, salt)
        assert key == key2

        # Different password should produce different key
        key3 = KeyManager.derive_sync_key("different-password", salt)
        assert key != key3

        # Different salt should produce different key
        key4 = KeyManager.derive_sync_key(password, KeyManager.generate_salt())
        assert key != key4

    def test_salt_generation(self):
        """Test cryptographically secure salt generation."""
        # Default length (32 bytes)
        salt1 = KeyManager.generate_salt()
        assert len(salt1) == 32

        # Custom length
        salt2 = KeyManager.generate_salt(64)
        assert len(salt2) == 64

        # Salts should be unique
        salt3 = KeyManager.generate_salt()
        assert salt1 != salt3

        # Minimum length enforced
        with pytest.raises(ValueError, match="at least 16 bytes"):
            KeyManager.generate_salt(8)

    def test_salt_minimum_length(self):
        """Test that short salts are rejected."""
        password = "password"
        short_salt = b"short"

        with pytest.raises(ValueError, match="at least 16 bytes"):
            KeyManager.derive_sync_key(password, short_salt)

    def test_generate_device_keypair(self):
        """Test RSA keypair generation."""
        private_key, public_key = KeyManager.generate_device_keypair()

        # Should be PEM format
        assert b"BEGIN PRIVATE KEY" in private_key
        assert b"END PRIVATE KEY" in private_key
        assert b"BEGIN PUBLIC KEY" in public_key
        assert b"END PUBLIC KEY" in public_key

        # Should be different keys each time
        private_key2, public_key2 = KeyManager.generate_device_keypair()
        assert private_key != private_key2
        assert public_key != public_key2

    def test_generate_random_key(self):
        """Test random key generation."""
        key1 = KeyManager.generate_random_key()

        # Should be 32 bytes
        assert len(key1) == 32

        # Should be unique
        key2 = KeyManager.generate_random_key()
        assert key1 != key2

    def test_pbkdf2_iterations(self):
        """Test that different iteration counts produce different keys."""
        password = "test-password"
        salt = KeyManager.generate_salt()

        key1 = KeyManager.derive_sync_key(password, salt, iterations=100_000)
        key2 = KeyManager.derive_sync_key(password, salt, iterations=200_000)

        # Different iterations should produce different keys
        assert key1 != key2


class TestChecksumValidator:
    """Test checksum validation functionality."""

    def test_calculate_checksum(self):
        """Test SHA-256 checksum calculation."""
        data = b"test data for checksum"

        checksum = ChecksumValidator.calculate_checksum(data)

        # Should be 64 character hex string (SHA-256)
        assert len(checksum) == 64
        assert all(c in "0123456789abcdef" for c in checksum)

        # Same data should produce same checksum
        checksum2 = ChecksumValidator.calculate_checksum(data)
        assert checksum == checksum2

    def test_verify_checksum_valid(self):
        """Test checksum verification with valid data."""
        data = b"important data"

        checksum = ChecksumValidator.calculate_checksum(data)
        assert ChecksumValidator.verify_checksum(data, checksum) is True

    def test_verify_checksum_invalid(self):
        """Test checksum verification with tampered data."""
        data = b"original data"
        checksum = ChecksumValidator.calculate_checksum(data)

        # Tampered data
        tampered = b"tampered data"
        assert ChecksumValidator.verify_checksum(tampered, checksum) is False

    def test_calculate_dict_checksum(self):
        """Test checksum calculation for dictionaries."""
        data1 = {"name": "test", "value": 123, "flag": True}
        data2 = {"flag": True, "name": "test", "value": 123}  # Different order

        checksum1 = ChecksumValidator.calculate_dict_checksum(data1)
        checksum2 = ChecksumValidator.calculate_dict_checksum(data2)

        # Should be same despite different order (keys are sorted)
        assert checksum1 == checksum2

    def test_empty_data_checksum(self):
        """Test checksum of empty data."""
        checksum = ChecksumValidator.calculate_checksum(b"")

        # Should produce valid checksum even for empty data
        assert len(checksum) == 64

    def test_large_data_checksum(self):
        """Test checksum of large data."""
        large_data = secrets.token_bytes(10 * 1024 * 1024)  # 10 MB

        checksum = ChecksumValidator.calculate_checksum(large_data)

        # Should handle large data
        assert len(checksum) == 64
        assert ChecksumValidator.verify_checksum(large_data, checksum)


class TestIntegration:
    """Integration tests for encryption layer components."""

    def test_end_to_end_encryption_flow(self):
        """Test complete encryption flow with key derivation."""
        # 1. User provides password
        password = "user-password-123"

        # 2. Generate salt and derive key
        salt = KeyManager.generate_salt()
        key = KeyManager.derive_sync_key(password, salt)

        # 3. Create encryptor
        encryptor = E2EEncryptor(key)

        # 4. Encrypt data with associated metadata
        plaintext = b"User's clipboard data"
        metadata = b"user-id: 123, device-id: abc"
        payload = encryptor.encrypt(plaintext, metadata)

        # 5. Verify checksum
        assert ChecksumValidator.verify_checksum(payload.ciphertext, payload.checksum)

        # 6. Serialize for network transmission
        json_data = json.dumps(payload.to_dict())

        # 7. Deserialize on receiving end
        received_payload = EncryptedPayload.from_dict(json.loads(json_data))

        # 8. Decrypt
        decrypted = encryptor.decrypt(received_payload, metadata)

        # 9. Verify result
        assert decrypted == plaintext

    def test_multiple_encryptions_same_key(self):
        """Test that same key can encrypt/decrypt multiple messages."""
        key = KeyManager.generate_random_key()
        encryptor = E2EEncryptor(key)

        messages = [
            b"message 1",
            b"message 2 with more data",
            b"message 3" * 1000,  # Larger message
        ]

        # Encrypt all messages
        payloads = [encryptor.encrypt(msg) for msg in messages]

        # Decrypt all messages
        decrypted = [encryptor.decrypt(payload) for payload in payloads]

        # All should match
        assert decrypted == messages

    def test_different_keys_cannot_decrypt(self):
        """Test that data encrypted with one key can't be decrypted with another."""
        key1 = KeyManager.generate_random_key()
        key2 = KeyManager.generate_random_key()

        encryptor1 = E2EEncryptor(key1)
        encryptor2 = E2EEncryptor(key2)

        plaintext = b"encrypted with key1"
        payload = encryptor1.encrypt(plaintext)

        # Try to decrypt with wrong key
        with pytest.raises(EncryptionError):
            encryptor2.decrypt(payload)
