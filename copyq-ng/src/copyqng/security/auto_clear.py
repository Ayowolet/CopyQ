"""Auto-clear rules: automatically flag/clear sensitive clipboard items."""
from __future__ import annotations
import re
import structlog
from copyqng.app.settings import SecuritySettings

logger = structlog.get_logger(__name__)

# Default sensitive patterns
DEFAULT_PATTERNS: list[str] = [
    r"\b\d{4}[\s\-]?\d{4}[\s\-]?\d{4}[\s\-]?\d{4}\b",          # Credit cards
    r"-----BEGIN\s+.*PRIVATE\s+KEY-----",                          # Private keys
    r"(?:password|passwd|pwd|secret|token|api[_-]?key)\s*[:=]\s*\S+",  # password=xxx patterns
    r"(?:AWS_SECRET|GITHUB_TOKEN|SLACK_TOKEN|NPM_TOKEN)\s*=\s*\S+",    # known env var secrets
]


class SensitiveContentMatch:
    """A single match of a sensitive pattern."""

    def __init__(self, pattern_name: str, matched_text: str, start: int, end: int) -> None:
        self.pattern_name = pattern_name
        self.matched_text = matched_text
        self.start = start
        self.end = end


class AutoClearManager:
    """Scans clipboard content against patterns and reports sensitive matches.

    Does NOT automatically delete -- it reports matches so the caller (e.g., the monitor)
    can decide whether to clear, redact, or warn the user.
    """

    def __init__(self, security_settings: SecuritySettings) -> None:
        self._enabled = security_settings.auto_clear_enabled
        # Merge user patterns with defaults
        user_patterns = security_settings.auto_clear_patterns
        all_patterns = DEFAULT_PATTERNS + user_patterns
        self._compiled: list[tuple[str, re.Pattern[str]]] = []
        for i, pat in enumerate(all_patterns):
            try:
                self._compiled.append((f"pattern_{i}", re.compile(pat, re.IGNORECASE)))
            except re.error:
                logger.warning("invalid_auto_clear_pattern", pattern=pat, index=i)

    @property
    def is_enabled(self) -> bool:
        """Whether auto-clear scanning is enabled."""
        return self._enabled

    def scan(self, content: str) -> list[SensitiveContentMatch]:
        """Scan content against all patterns. Returns list of matches (empty if clean)."""
        if not self._enabled:
            return []
        matches: list[SensitiveContentMatch] = []
        for name, compiled in self._compiled:
            for m in compiled.finditer(content):
                matches.append(SensitiveContentMatch(
                    pattern_name=name,
                    matched_text=m.group(),
                    start=m.start(),
                    end=m.end(),
                ))
        if matches:
            logger.info("sensitive_content_detected", count=len(matches), content_preview=content[:50])
        return matches

    def is_sensitive(self, content: str) -> bool:
        """Quick check: is any sensitive pattern present?"""
        return len(self.scan(content)) > 0

    def redact(self, content: str) -> str:
        """Replace all sensitive matches with [REDACTED]."""
        if not self._enabled:
            return content
        result = content
        # Process in reverse order of position to maintain correct offsets
        all_matches = sorted(self.scan(content), key=lambda m: m.start, reverse=True)
        for match in all_matches:
            result = result[:match.start] + "[REDACTED]" + result[match.end:]
        return result
