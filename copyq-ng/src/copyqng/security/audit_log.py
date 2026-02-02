"""Audit log with HMAC-chained signatures for tamper detection."""
from __future__ import annotations
import hashlib
import hmac
import json
import os
import time
from datetime import datetime, timezone
import structlog
from copyqng.app.settings import AppSettings
from copyqng.models.metadata import AuditLogEntry

logger = structlog.get_logger(__name__)

# The HMAC key is derived from a fixed label + a per-install secret stored in keyring
KEYRING_SERVICE = "copyq-ng-audit"
KEYRING_HMAC_KEY = "audit_hmac_key"


class AuditLogger:
    """Records actions with HMAC signatures chained from the previous entry.

    Each entry's signature = HMAC-SHA256(key, prev_signature + action + item_id + details + timestamp).
    The chain allows offline tamper detection: walk the log and verify each link.
    """

    def __init__(self, settings: AppSettings) -> None:
        self._settings = settings
        self._hmac_key = self._get_or_create_hmac_key()
        self._last_signature: str | None = None

    def _get_or_create_hmac_key(self) -> bytes:
        """Retrieve or generate the HMAC key from the system keyring."""
        import keyring as kr
        existing = kr.get_password(KEYRING_SERVICE, KEYRING_HMAC_KEY)
        if existing:
            return existing.encode("utf-8")
        key = os.urandom(32)
        kr.set_password(KEYRING_SERVICE, KEYRING_HMAC_KEY, key.decode("latin-1"))
        return key

    def log_action(self, action: str, item_id: int | None = None, details: str | None = None) -> AuditLogEntry:
        """Create a new audit log entry with a valid signature.

        Returns an AuditLogEntry model instance (caller is responsible for persisting it).
        """
        now = datetime.now(tz=timezone.utc)
        timestamp_str = now.isoformat()

        # Build the payload for HMAC
        prev_sig = self._last_signature or ""
        payload = f"{prev_sig}{action}{item_id or ''}{details or ''}{timestamp_str}"
        signature = hmac.new(self._hmac_key, payload.encode("utf-8"), hashlib.sha256).hexdigest()

        entry = AuditLogEntry(
            action=action,
            item_id=item_id,
            details=details,
            timestamp=now,
            signature=signature,
            prev_signature=self._last_signature,
        )
        self._last_signature = signature
        logger.debug("audit_logged", action=action, item_id=item_id)
        return entry

    def verify_chain(self, entries: list[AuditLogEntry]) -> list[tuple[AuditLogEntry, bool]]:
        """Verify the signature chain of a sequence of audit entries.

        Returns list of (entry, is_valid) tuples.
        """
        results: list[tuple[AuditLogEntry, bool]] = []
        prev_sig: str | None = None
        for entry in entries:
            timestamp_str = entry.timestamp.isoformat()
            expected_prev = prev_sig or ""
            payload = f"{expected_prev}{entry.action}{entry.item_id or ''}{entry.details or ''}{timestamp_str}"
            expected_sig = hmac.new(self._hmac_key, payload.encode("utf-8"), hashlib.sha256).hexdigest()
            is_valid = hmac.compare_digest(expected_sig, entry.signature)
            results.append((entry, is_valid))
            prev_sig = entry.signature
        return results
