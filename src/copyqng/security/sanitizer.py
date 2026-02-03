"""Content sanitization for privacy and security.

This module provides:
- URL sanitization (remove tracking parameters)
- Sensitive content detection
- Application blocking
"""

import re
from typing import Optional
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import psutil

from copyqng.config.settings import get_settings
from copyqng.utils.content_detection import is_sensitive_content
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)

# Common tracking parameters to remove
TRACKING_PARAMETERS = {
    # Google Analytics
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    # Facebook
    "fbclid",
    "fb_action_ids",
    "fb_action_types",
    "fb_source",
    # Other tracking
    "gclid",  # Google Click ID
    "dclid",  # DoubleClick ID
    "msclkid",  # Microsoft Click ID
    "mc_cid",  # Mailchimp Campaign ID
    "mc_eid",  # Mailchimp Email ID
    "_ga",  # Google Analytics
    "yclid",  # Yandex Click ID
    # Amazon
    "tag",
    "ref_",
    "ref",
    # Social media
    "igshid",  # Instagram
    "s",  # Various
}


def sanitize_url(url: str) -> str:
    """Remove tracking parameters from URL.

    Args:
        url: URL to sanitize

    Returns:
        Sanitized URL with tracking parameters removed
    """
    if not url or not isinstance(url, str):
        return url

    try:
        parsed = urlparse(url)

        # Parse query parameters
        params = parse_qs(parsed.query)

        # Remove tracking parameters
        cleaned_params = {k: v for k, v in params.items() if not _is_tracking_param(k)}

        # Rebuild query string
        new_query = urlencode(cleaned_params, doseq=True)

        # Rebuild URL
        sanitized = urlunparse(
            (
                parsed.scheme,
                parsed.netloc,
                parsed.path,
                parsed.params,
                new_query,
                parsed.fragment,
            )
        )

        if sanitized != url:
            logger.debug("url_sanitized", original_length=len(url), sanitized_length=len(sanitized))

        return sanitized

    except Exception as e:
        logger.error("url_sanitization_failed", url=url[:100], error=str(e))
        return url


def _is_tracking_param(param: str) -> bool:
    """Check if parameter is a tracking parameter.

    Args:
        param: Parameter name

    Returns:
        True if tracking parameter
    """
    param_lower = param.lower()

    # Exact match
    if param_lower in TRACKING_PARAMETERS:
        return True

    # Prefix match for some patterns
    tracking_prefixes = ["utm_", "fb_", "ref_", "_ga"]
    return any(param_lower.startswith(prefix) for prefix in tracking_prefixes)


def sanitize_text(text: str) -> str:
    """Sanitize text by removing/replacing sensitive patterns.

    Args:
        text: Text to sanitize

    Returns:
        Sanitized text
    """
    settings = get_settings()

    if not settings.enable_url_sanitization:
        return text

    # Find and sanitize URLs
    url_pattern = re.compile(
        r"https?://(?:www\.)?[-a-zA-Z0-9@:%._\+~#=]{1,256}\.[a-zA-Z0-9()]{1,6}\b"
        r"(?:[-a-zA-Z0-9()@:%_\+.~#?&/=]*)"
    )

    def replace_url(match: re.Match) -> str:
        url = match.group(0)
        return sanitize_url(url)

    sanitized = url_pattern.sub(replace_url, text)

    return sanitized


def detect_sensitive_patterns(text: str) -> list[str]:
    """Detect sensitive patterns in text.

    Args:
        text: Text to check

    Returns:
        List of detected sensitive pattern types
    """
    detected = []

    if not text:
        return detected

    # Use existing detection from content_detection
    if is_sensitive_content(text):
        # Identify specific types
        if re.search(r"\b(?:\d{4}[-\s]?){3}\d{4}\b", text):
            detected.append("credit_card")

        if re.search(r"-----BEGIN .* PRIVATE KEY-----", text):
            detected.append("private_key")

        if re.search(r"(?:password|passwd|pwd)\s*[:=]\s*\S+", text, re.IGNORECASE):
            detected.append("password")

        if re.search(
            r"(?:api[_-]?key|token|secret)\s*[:=]\s*['\"]?[\w-]{20,}", text, re.IGNORECASE
        ):
            detected.append("api_key")

        if re.search(
            r"\b(?:0x[a-fA-F0-9]{40}|[13][a-km-zA-HJ-NP-Z1-9]{25,34}|bc1[a-z0-9]{39,87})\b", text
        ):
            detected.append("crypto_address")

    return detected


def should_block_app(app_name: str) -> bool:
    """Check if application should be blocked from clipboard monitoring.

    Args:
        app_name: Application name

    Returns:
        True if blocked, False otherwise
    """
    if not app_name:
        return False

    settings = get_settings()
    blocked_apps = settings.blocked_apps

    app_lower = app_name.lower()

    for blocked in blocked_apps:
        if blocked.lower() in app_lower:
            logger.debug("app_blocked", app=app_name)
            return True

    return False


def get_active_window_app() -> Optional[str]:
    """Get the currently active application name.

    Returns:
        Application name or None if not detected

    Note:
        This is platform-specific and may not work on all systems.
    """
    try:
        # Try to get foreground process
        # This is a basic implementation using psutil
        # More sophisticated detection would require platform-specific code

        import sys

        if sys.platform == "darwin":
            # macOS-specific
            try:
                from AppKit import NSWorkspace

                active_app = NSWorkspace.sharedWorkspace().frontmostApplication()
                if active_app:
                    return active_app.localizedName()
            except ImportError:
                pass

        elif sys.platform == "win32":
            # Windows-specific
            try:
                import win32gui
                import win32process

                hwnd = win32gui.GetForegroundWindow()
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                process = psutil.Process(pid)
                return process.name()
            except (ImportError, Exception):
                pass

        elif sys.platform.startswith("linux"):
            # Linux-specific (requires additional tools)
            # This is a simplified version
            pass

    except Exception as e:
        logger.error("get_active_app_failed", error=str(e))

    return None


def sanitize_clipboard_data(data: dict[str, bytes]) -> dict[str, bytes]:
    """Sanitize clipboard data.

    Args:
        data: Dictionary of MIME type to content

    Returns:
        Sanitized data dictionary
    """
    sanitized = {}

    for mime_type, content in data.items():
        if mime_type == "text/plain":
            # Sanitize text content
            try:
                text = content.decode("utf-8", errors="ignore")
                sanitized_text = sanitize_text(text)
                sanitized[mime_type] = sanitized_text.encode("utf-8")
            except Exception:
                sanitized[mime_type] = content
        else:
            # Keep other MIME types as-is
            sanitized[mime_type] = content

    return sanitized


class ContentSanitizer:
    """Content sanitizer with configuration."""

    def __init__(self) -> None:
        """Initialize sanitizer."""
        self.settings = get_settings()

    def sanitize_url(self, url: str) -> str:
        """Sanitize URL if enabled in settings.

        Args:
            url: URL to sanitize

        Returns:
            Sanitized URL
        """
        if self.settings.enable_url_sanitization:
            return sanitize_url(url)
        return url

    def sanitize_data(self, data: dict[str, bytes]) -> dict[str, bytes]:
        """Sanitize clipboard data if enabled in settings.

        Args:
            data: Clipboard data

        Returns:
            Sanitized data
        """
        if self.settings.enable_url_sanitization:
            return sanitize_clipboard_data(data)
        return data

    def detect_sensitive(self, text: str) -> list[str]:
        """Detect sensitive content patterns.

        Args:
            text: Text to check

        Returns:
            List of detected sensitive patterns
        """
        return detect_sensitive_patterns(text)

    def should_block(self, app_name: str) -> bool:
        """Check if app should be blocked.

        Args:
            app_name: Application name

        Returns:
            True if blocked
        """
        return should_block_app(app_name)


# Global sanitizer instance
_sanitizer: Optional[ContentSanitizer] = None


def get_sanitizer() -> ContentSanitizer:
    """Get global sanitizer instance.

    Returns:
        ContentSanitizer instance
    """
    global _sanitizer
    if _sanitizer is None:
        _sanitizer = ContentSanitizer()
    return _sanitizer
