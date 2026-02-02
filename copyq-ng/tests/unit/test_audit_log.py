"""Unit tests for AuditLogger – signature chaining and chain verification.

AuditLogger may touch keyring internally; we mock it to keep tests hermetic.
"""

import pytest
from unittest.mock import patch, MagicMock

from copyqng.security.audit_log import AuditLogger
from copyqng.models.metadata import AuditLogEntry


# ---------------------------------------------------------------------------
# Mock target – adjust if the import path inside audit_log differs.
# ---------------------------------------------------------------------------

# We patch both possible import paths for keyring so the logger never hits
# the real credential store.
KEYRING_PATCHES = [
    "copyqng.security.audit_log.keyring.get_password",
    "copyqng.security.audit_log.keyring.set_password",
]


@pytest.fixture
def logger() -> AuditLogger:
    """AuditLogger with keyring fully mocked."""
    with patch("copyqng.security.audit_log.keyring.get_password", return_value="mock_key"), \
         patch("copyqng.security.audit_log.keyring.set_password"):
        yield AuditLogger()


# ---------------------------------------------------------------------------
# Basic logging
# ---------------------------------------------------------------------------


class TestLogAction:
    def test_log_action_returns_entry_with_signature(self, logger: AuditLogger):
        """log_action returns an AuditLogEntry that carries a non-empty signature."""
        entry = logger.log_action(
            action="CREATE",
            clipboard_item_id=1,
        )
        assert isinstance(entry, AuditLogEntry)
        assert entry.signature is not None
        assert len(entry.signature) > 0

    def test_log_action_without_item_id(self, logger: AuditLogger):
        """Actions like EXPORT that are not tied to a single item still log."""
        entry = logger.log_action(action="EXPORT", clipboard_item_id=None)
        assert entry.clipboard_item_id is None
        assert entry.action == "EXPORT"
        assert entry.signature is not None

    def test_log_action_with_details(self, logger: AuditLogger):
        """Extra details dict is stored on the entry."""
        entry = logger.log_action(
            action="UPDATE",
            clipboard_item_id=5,
            details={"old_content": "a", "new_content": "b"},
        )
        assert entry.details is not None
        assert "old_content" in entry.details or entry.details.get("old_content") == "a"


# ---------------------------------------------------------------------------
# Signature chaining
# ---------------------------------------------------------------------------


class TestSignatureChaining:
    def test_log_action_chains_signatures(self, logger: AuditLogger):
        """The second entry's prev_signature equals the first entry's signature."""
        first = logger.log_action(action="CREATE", clipboard_item_id=1)
        second = logger.log_action(action="UPDATE", clipboard_item_id=1)
        assert second.prev_signature == first.signature
        # And they are distinct signatures
        assert first.signature != second.signature


# ---------------------------------------------------------------------------
# Chain verification
# ---------------------------------------------------------------------------


class TestVerifyChain:
    def test_verify_chain_valid(self, logger: AuditLogger):
        """A freshly produced chain passes verification."""
        logger.log_action(action="CREATE", clipboard_item_id=1)
        logger.log_action(action="UPDATE", clipboard_item_id=1)
        logger.log_action(action="DELETE", clipboard_item_id=1)
        chain = logger.get_chain()
        assert logger.verify_chain(chain) is True

    def test_verify_chain_tampered_detects_invalid(self, logger: AuditLogger):
        """Mutating one entry's action field causes verification to fail."""
        logger.log_action(action="CREATE", clipboard_item_id=1)
        logger.log_action(action="UPDATE", clipboard_item_id=1)
        chain = logger.get_chain()
        # Tamper with the first entry
        chain[0].action = "TAMPERED"
        assert logger.verify_chain(chain) is False
