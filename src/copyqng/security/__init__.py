"""Security and privacy features."""

from copyqng.security.auto_clear import (
    AutoClearManager,
    AutoClearRule,
    ContentBasedAutoClearRule,
    TimeBasedAutoClearRule,
    get_auto_clear_manager,
)
from copyqng.security.sanitizer import ContentSanitizer, get_sanitizer, sanitize_url
from copyqng.security.vault import Vault, VaultError, get_vault

__all__ = [
    "Vault",
    "VaultError",
    "get_vault",
    "ContentSanitizer",
    "get_sanitizer",
    "sanitize_url",
    "AutoClearManager",
    "AutoClearRule",
    "TimeBasedAutoClearRule",
    "ContentBasedAutoClearRule",
    "get_auto_clear_manager",
]
