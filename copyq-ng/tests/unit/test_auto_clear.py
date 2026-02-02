"""Unit tests for AutoClearManager – sensitive-content scanning, detection,
and redaction."""

import pytest

from copyqng.security.auto_clear import AutoClearManager


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def manager() -> AutoClearManager:
    """Enabled AutoClearManager."""
    return AutoClearManager(enabled=True)


@pytest.fixture
def disabled_manager() -> AutoClearManager:
    return AutoClearManager(enabled=False)


# ---------------------------------------------------------------------------
# Scan – positive detections
# ---------------------------------------------------------------------------


class TestScanDetections:
    def test_scan_detects_credit_card(self, manager: AutoClearManager):
        """Visa-style test number is flagged."""
        findings = manager.scan("My card is 4111 1111 1111 1111 ok?")
        assert len(findings) >= 1
        types = [f.get("type", f) if isinstance(f, dict) else str(f) for f in findings]
        assert any("credit_card" in str(t).lower() or "card" in str(t).lower() for t in types)

    def test_scan_detects_private_key(self, manager: AutoClearManager):
        text = "-----BEGIN RSA PRIVATE KEY-----\nMIIE...\n-----END RSA PRIVATE KEY-----"
        findings = manager.scan(text)
        assert len(findings) >= 1
        types = [str(f) for f in findings]
        assert any("private_key" in t.lower() or "key" in t.lower() for t in types)

    def test_scan_detects_password_pattern(self, manager: AutoClearManager):
        """Common password= assignment patterns are flagged."""
        text = 'password="s3cr3t_p@ssw0rd"'
        findings = manager.scan(text)
        assert len(findings) >= 1


# ---------------------------------------------------------------------------
# Scan – negative (clean content)
# ---------------------------------------------------------------------------


class TestScanClean:
    def test_scan_clean_content_returns_empty(self, manager: AutoClearManager):
        """Innocuous text produces no findings."""
        findings = manager.scan("Hello, this is a perfectly normal sentence.")
        assert findings == []


# ---------------------------------------------------------------------------
# is_sensitive
# ---------------------------------------------------------------------------


class TestIsSensitive:
    def test_is_sensitive_true(self, manager: AutoClearManager):
        assert manager.is_sensitive("4111 1111 1111 1111") is True

    def test_is_sensitive_false(self, manager: AutoClearManager):
        assert manager.is_sensitive("Just a regular note") is False

    def test_is_sensitive_private_key(self, manager: AutoClearManager):
        key = "-----BEGIN EC PRIVATE KEY-----\ndata\n-----END EC PRIVATE KEY-----"
        assert manager.is_sensitive(key) is True


# ---------------------------------------------------------------------------
# Redaction
# ---------------------------------------------------------------------------


class TestRedact:
    def test_redact_replaces_credit_card(self, manager: AutoClearManager):
        original = "Card number: 4111 1111 1111 1111 end"
        redacted = manager.redact(original)
        # The 16-digit sequence must be gone
        assert "4111 1111 1111 1111" not in redacted
        # But surrounding text should remain
        assert "Card number:" in redacted

    def test_redact_multiple_matches(self, manager: AutoClearManager):
        original = (
            'password="secret123" and card 4111 1111 1111 1111'
        )
        redacted = manager.redact(original)
        assert "secret123" not in redacted
        assert "4111 1111 1111 1111" not in redacted

    def test_redact_clean_text_unchanged(self, manager: AutoClearManager):
        text = "Nothing sensitive here at all."
        assert manager.redact(text) == text


# ---------------------------------------------------------------------------
# Disabled manager
# ---------------------------------------------------------------------------


class TestDisabledManager:
    def test_disabled_manager_scan_returns_empty(self, disabled_manager: AutoClearManager):
        """When the manager is disabled, scan always returns an empty list
        regardless of the content."""
        findings = disabled_manager.scan("4111 1111 1111 1111")
        assert findings == []
