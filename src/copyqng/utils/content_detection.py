"""Content detection and classification utilities.

This module provides regex-based content classification for clipboard items:
- URLs (http/https)
- Email addresses
- Phone numbers
- File paths
- IP addresses
- Code snippets
- Credit card numbers (for security detection)
- Cryptocurrency addresses
- Hexadecimal values
"""

import re
from enum import Enum
from typing import List, Optional, Set


class ContentType(Enum):
    """Detected content types."""

    TEXT = "text"
    URL = "url"
    EMAIL = "email"
    PHONE = "phone"
    FILE_PATH = "file_path"
    IP_ADDRESS = "ip_address"
    CODE = "code"
    JSON = "json"
    XML = "xml"
    MARKDOWN = "markdown"
    CREDIT_CARD = "credit_card"
    CRYPTO_ADDRESS = "crypto_address"
    HEX_VALUE = "hex_value"
    UUID = "uuid"
    COLOR_CODE = "color_code"
    DATE = "date"
    TIME = "time"


# Regex patterns for content detection
PATTERNS = {
    ContentType.URL: re.compile(
        r"https?://(?:www\.)?[-a-zA-Z0-9@:%._\+~#=]{1,256}\.[a-zA-Z0-9()]{1,6}\b"
        r"(?:[-a-zA-Z0-9()@:%_\+.~#?&/=]*)"
    ),
    ContentType.EMAIL: re.compile(
        r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b"
    ),
    ContentType.PHONE: re.compile(
        r"(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b"
    ),
    ContentType.FILE_PATH: re.compile(
        r"(?:[a-zA-Z]:)?(?:[/\\][^/\\<>:\"|?*\n\r]+)+"
    ),
    ContentType.IP_ADDRESS: re.compile(
        r"\b(?:(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}"
        r"(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\b"
    ),
    ContentType.CREDIT_CARD: re.compile(
        r"\b(?:\d{4}[-\s]?){3}\d{4}\b"
    ),
    ContentType.CRYPTO_ADDRESS: re.compile(
        r"\b(?:0x[a-fA-F0-9]{40}|"  # Ethereum
        r"[13][a-km-zA-HJ-NP-Z1-9]{25,34}|"  # Bitcoin
        r"bc1[a-z0-9]{39,87})\b"  # Bitcoin Bech32
    ),
    ContentType.HEX_VALUE: re.compile(
        r"\b0x[a-fA-F0-9]+\b"
    ),
    ContentType.UUID: re.compile(
        r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
        r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
    ),
    ContentType.COLOR_CODE: re.compile(
        r"#[0-9a-fA-F]{3,8}\b"
    ),
    ContentType.DATE: re.compile(
        r"\b\d{4}[-/]\d{1,2}[-/]\d{1,2}\b|"
        r"\b\d{1,2}[-/]\d{1,2}[-/]\d{2,4}\b"
    ),
    ContentType.TIME: re.compile(
        r"\b\d{1,2}:\d{2}(?::\d{2})?(?:\s?[AP]M)?\b"
    ),
}


def detect_content_types(text: str) -> Set[ContentType]:
    """Detect content types in text using regex patterns.

    Args:
        text: Text to analyze

    Returns:
        Set of detected content types
    """
    if not text or not isinstance(text, str):
        return {ContentType.TEXT}

    detected = set()

    # Check regex patterns
    for content_type, pattern in PATTERNS.items():
        if pattern.search(text):
            detected.add(content_type)

    # Check for structured formats
    if _is_json(text):
        detected.add(ContentType.JSON)
    elif _is_xml(text):
        detected.add(ContentType.XML)
    elif _is_markdown(text):
        detected.add(ContentType.MARKDOWN)
    elif _is_code(text):
        detected.add(ContentType.CODE)

    # Always include TEXT as a fallback
    if not detected:
        detected.add(ContentType.TEXT)

    return detected


def _is_json(text: str) -> bool:
    """Check if text is JSON format.

    Args:
        text: Text to check

    Returns:
        True if text appears to be JSON
    """
    text = text.strip()
    if not text:
        return False

    # Quick check for JSON structure
    if (text.startswith("{") and text.endswith("}")) or (
        text.startswith("[") and text.endswith("]")
    ):
        try:
            import json

            json.loads(text)
            return True
        except (json.JSONDecodeError, ValueError):
            pass

    return False


def _is_xml(text: str) -> bool:
    """Check if text is XML format.

    Args:
        text: Text to check

    Returns:
        True if text appears to be XML
    """
    text = text.strip()
    if not text:
        return False

    # Check for XML declaration or root element
    if text.startswith("<?xml") or (text.startswith("<") and text.endswith(">")):
        return bool(re.match(r"<[^>]+>", text))

    return False


def _is_markdown(text: str) -> bool:
    """Check if text is Markdown format.

    Args:
        text: Text to check

    Returns:
        True if text appears to be Markdown
    """
    if not text:
        return False

    # Check for common Markdown patterns
    markdown_patterns = [
        r"^#{1,6}\s+",  # Headers
        r"\[.+\]\(.+\)",  # Links
        r"!\[.*\]\(.+\)",  # Images
        r"^\s*[-*+]\s+",  # Unordered lists
        r"^\s*\d+\.\s+",  # Ordered lists
        r"```[\s\S]*?```",  # Code blocks
        r"`[^`]+`",  # Inline code
        r"\*\*[^*]+\*\*",  # Bold
        r"__[^_]+__",  # Bold alternative
        r"\*[^*]+\*",  # Italic
        r"_[^_]+_",  # Italic alternative
    ]

    for pattern in markdown_patterns:
        if re.search(pattern, text, re.MULTILINE):
            return True

    return False


def _is_code(text: str) -> bool:
    """Check if text is code.

    Args:
        text: Text to check

    Returns:
        True if text appears to be code
    """
    if not text:
        return False

    # Code indicators
    code_patterns = [
        r"^\s*(?:def|class|function|const|let|var|import|from|public|private)\s+",
        r"^\s*(?:if|for|while|switch|try|catch)\s*\(",
        r"[{};]\s*$",  # Common code line endings
        r"^\s*//|^\s*/\*|^\s*#",  # Comments
        r"=>\s*{",  # Arrow functions
        r"^\s*@\w+",  # Decorators/annotations
    ]

    lines = text.split("\n")

    # Check for indentation patterns (common in code)
    indented_lines = sum(1 for line in lines if line.startswith(("    ", "\t")))
    if indented_lines > len(lines) * 0.3:  # >30% indented
        return True

    # Check for code patterns
    for pattern in code_patterns:
        if re.search(pattern, text, re.MULTILINE):
            return True

    return False


def is_sensitive_content(text: str) -> bool:
    """Check if text contains sensitive information.

    Args:
        text: Text to check

    Returns:
        True if text contains sensitive patterns
    """
    if not text:
        return False

    detected = detect_content_types(text)

    # Sensitive types
    sensitive_types = {
        ContentType.CREDIT_CARD,
        ContentType.CRYPTO_ADDRESS,
    }

    # Check for private keys
    if re.search(r"-----BEGIN .* PRIVATE KEY-----", text):
        return True

    # Check for password-like patterns
    if re.search(r"(?:password|passwd|pwd)\s*[:=]\s*\S+", text, re.IGNORECASE):
        return True

    # Check for API keys/tokens
    if re.search(r"(?:api[_-]?key|token|secret)\s*[:=]\s*['\"]?[\w-]{20,}", text, re.IGNORECASE):
        return True

    return bool(detected & sensitive_types)


def detect_language(text: str) -> Optional[str]:
    """Detect programming language from code snippet.

    Args:
        text: Code text

    Returns:
        Language name or None if not detected
    """
    if not text or not _is_code(text):
        return None

    # Language-specific patterns
    language_patterns = {
        "python": [
            r"^\s*(?:def|class|import|from)\s+",
            r"^\s*@\w+",
            r":\s*$",
            r"\bprint\s*\(",
        ],
        "javascript": [
            r"^\s*(?:function|const|let|var|class)\s+",
            r"=>\s*{",
            r"\bconsole\.log\s*\(",
            r"^\s*import\s+.*\s+from\s+",
        ],
        "java": [
            r"^\s*(?:public|private|protected)\s+(?:static\s+)?(?:class|void|int)",
            r"\bSystem\.out\.println\s*\(",
            r"^\s*package\s+",
            r"^\s*import\s+java\.",
        ],
        "cpp": [
            r"#include\s*<",
            r"^\s*(?:class|struct|namespace)\s+",
            r"\bstd::",
            r"cout\s*<<",
        ],
        "go": [
            r"^\s*package\s+",
            r"^\s*func\s+",
            r"^\s*import\s+\(",
            r":=\s*",
        ],
        "rust": [
            r"^\s*fn\s+",
            r"^\s*pub\s+",
            r"^\s*use\s+",
            r"!\[",
        ],
        "ruby": [
            r"^\s*(?:def|class|module)\s+",
            r"^\s*require\s+",
            r"\bputs\s+",
            r"\.each\s+do\b",
        ],
        "php": [
            r"<\?php",
            r"^\s*function\s+",
            r"\$\w+",
            r"->",
        ],
        "shell": [
            r"^#!/bin/(?:bash|sh)",
            r"^\s*(?:export|source|alias)\s+",
            r"\$\{?\w+\}?",
            r"\|\s*\w+",
        ],
        "sql": [
            r"^\s*(?:SELECT|INSERT|UPDATE|DELETE|CREATE|ALTER|DROP)\s+",
            r"\bFROM\s+",
            r"\bWHERE\s+",
            r";$",
        ],
    }

    # Score each language
    scores = {}
    for lang, patterns in language_patterns.items():
        score = sum(1 for pattern in patterns if re.search(pattern, text, re.MULTILINE | re.IGNORECASE))
        if score > 0:
            scores[lang] = score

    if not scores:
        return None

    # Return language with highest score
    return max(scores, key=scores.get)


def get_content_summary(text: str, max_length: int = 100) -> str:
    """Get a summary of the content.

    Args:
        text: Text to summarize
        max_length: Maximum summary length

    Returns:
        Content summary
    """
    if not text:
        return ""

    # Clean text
    text = text.strip()

    # Truncate if needed
    if len(text) <= max_length:
        return text

    # Find a good break point
    truncated = text[:max_length]
    last_space = truncated.rfind(" ")

    if last_space > max_length * 0.7:  # If space is in last 30%
        return truncated[:last_space] + "..."

    return truncated + "..."


def extract_urls(text: str) -> List[str]:
    """Extract all URLs from text.

    Args:
        text: Text to search

    Returns:
        List of URLs found
    """
    if not text:
        return []

    pattern = PATTERNS[ContentType.URL]
    return pattern.findall(text)


def extract_emails(text: str) -> List[str]:
    """Extract all email addresses from text.

    Args:
        text: Text to search

    Returns:
        List of email addresses found
    """
    if not text:
        return []

    pattern = PATTERNS[ContentType.EMAIL]
    return pattern.findall(text)
