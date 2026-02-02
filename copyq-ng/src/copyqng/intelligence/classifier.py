"""Automatic content classification using regex pattern matching."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from copyqng.models.clipboard_item import ContentType
import structlog

logger = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class ClassificationResult:
    """Result of classifying a piece of content.

    Attributes:
        primary_type:      The single most-likely ContentType.
        confidence:        Normalised confidence in *primary_type* (0.0 – 1.0).
        detected_types:    All detected types sorted by descending score as
                           ``(ContentType, score)`` tuples.
        detected_entities: Structured extraction keyed by entity kind.
    """
    primary_type: ContentType
    confidence: float  # 0.0 to 1.0
    detected_types: list[tuple[ContentType, float]] = field(default_factory=list)
    detected_entities: dict[str, list[str]] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Compiled regex patterns  (module-level so they are compiled exactly once)
# ---------------------------------------------------------------------------

_URL_RE = re.compile(r'https?://[^\s<>"{}|\\^`\[\]]+', re.IGNORECASE)
_EMAIL_RE = re.compile(r'[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}')
_PHONE_RE = re.compile(
    r'(?:\+\d{1,3}[\s\-.]?)?(?:\(\d{1,4}\)[\s\-.]?)?[\d]{2,4}[\s\-.]?[\d]{2,4}[\s\-.]?[\d]{2,9}'
)
_CREDIT_CARD_RE = re.compile(r'\b\d{4}[\s\-]?\d{4}[\s\-]?\d{4}[\s\-]?\d{4}\b')
_PRIVATE_KEY_RE = re.compile(r'-----BEGIN\s+.*PRIVATE KEY-----')
_IPV4_RE = re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b')
_ADDRESS_RE = re.compile(
    r'\b(?:\d{1,5}\s+)?'
    r'(?:[A-Za-z\s]+(?:St|Street|Ave|Avenue|Blvd|Boulevard|Dr|Drive|Rd|Road|Ln|Lane|Ct|Court|Pl|Place)\.?)'
    r'\s*,?\s*(?:[A-Za-z\s]+),?\s*(?:[A-Z]{2}|[A-Za-z\s]+)\s+\d{5}(?:\-\d{4})?\b'
)

# Code-detection heuristic patterns
_CODE_INDICATORS: list[re.Pattern[str]] = [
    re.compile(r'^\s*(import |from .+ import |#include|using namespace|package )'),
    re.compile(r'^\s*(def |class |func |function |fn |pub fn |async fn )'),
    re.compile(r'^\s*(if\s*\(|for\s*\(|while\s*\(|switch\s*\()'),
    re.compile(r'[{};]\s*$'),
    re.compile(r'=>\s*[{(\[]'),
    re.compile(r'\b(const|let|var|int|str|bool|void|return|public|private)\b'),
]


# ---------------------------------------------------------------------------
# Classifier
# ---------------------------------------------------------------------------

class ContentClassifier:
    """Classifies clipboard content using compiled regex patterns.

    Thread-safe — all state is read-only after module load; no mutable
    instance variables are used during classification.
    """

    # Weight constants – tuned so that a single strong match already dominates.
    _CREDENTIAL_WEIGHT: float = 0.95
    _URL_BASE_WEIGHT: float = 0.8
    _EMAIL_BASE_WEIGHT: float = 0.9
    _PHONE_BASE_WEIGHT: float = 0.7
    _ADDRESS_BASE_WEIGHT: float = 0.75
    _PLAIN_TEXT_WEIGHT: float = 0.3

    # ---------------------------------------------------------------------------
    # Public API
    # ---------------------------------------------------------------------------

    def classify(self, content: str) -> ClassificationResult:
        """Classify *content* and return a full :class:`ClassificationResult`.

        Algorithm
        ---------
        1. Run every entity detector and collect raw matches.
        2. Build a ``scores`` dict mapping each ``ContentType`` to a float
           weight.  The weight for each type is computed from the number of
           matches found (capped at 3 for normalisation).
        3. If ``_is_code()`` returns > 0.5 the CODE score is set to that value.
        4. If no type scores above the plain-text threshold the content is
           labelled TEXT with a low confidence.
        5. The highest-scoring type becomes *primary_type*.  *confidence* is
           the max score clamped to [0, 1].
        """
        if not content:
            logger.debug("classify_empty_content")
            return ClassificationResult(
                primary_type=ContentType.TEXT,
                confidence=0.0,
                detected_types=[(ContentType.TEXT, 0.0)],
                detected_entities={},
            )

        # --- entity extraction -------------------------------------------------
        urls: list[str] = self._detect_urls(content)
        emails: list[str] = self._detect_emails(content)
        phones: list[str] = self._detect_phones(content)
        credit_cards: list[str] = self._detect_credentials(content)
        addresses: list[str] = self._detect_addresses(content)

        # --- score accumulation ------------------------------------------------
        scores: dict[ContentType, float] = {}

        # Private-key pattern -> strong CREDENTIAL signal (takes priority)
        if _PRIVATE_KEY_RE.search(content):
            scores[ContentType.CREDENTIAL] = self._CREDENTIAL_WEIGHT
            logger.debug("classify_private_key_detected")

        if urls:
            count_factor: float = min(len(urls), 3) / 3.0
            scores[ContentType.URL] = scores.get(ContentType.URL, 0.0) + self._URL_BASE_WEIGHT * count_factor

        if emails:
            count_factor = min(len(emails), 3) / 3.0
            scores[ContentType.EMAIL] = scores.get(ContentType.EMAIL, 0.0) + self._EMAIL_BASE_WEIGHT * count_factor

        if phones:
            count_factor = min(len(phones), 3) / 3.0
            scores[ContentType.PHONE] = scores.get(ContentType.PHONE, 0.0) + self._PHONE_BASE_WEIGHT * count_factor

        # Credit cards add to CREDENTIAL score
        if credit_cards:
            count_factor = min(len(credit_cards), 3) / 3.0
            scores[ContentType.CREDENTIAL] = scores.get(ContentType.CREDENTIAL, 0.0) + self._CREDENTIAL_WEIGHT * count_factor

        if addresses:
            count_factor = min(len(addresses), 3) / 3.0
            scores[ContentType.ADDRESS] = scores.get(ContentType.ADDRESS, 0.0) + self._ADDRESS_BASE_WEIGHT * count_factor

        # Code heuristic
        code_confidence: float = self._is_code(content)
        if code_confidence > 0.5:
            scores[ContentType.CODE] = scores.get(ContentType.CODE, 0.0) + code_confidence

        # Fallback: plain text when nothing else matched
        if not scores:
            scores[ContentType.TEXT] = self._PLAIN_TEXT_WEIGHT

        # --- derive result -----------------------------------------------------
        # Sort by descending score
        sorted_types: list[tuple[ContentType, float]] = sorted(
            scores.items(), key=lambda pair: pair[1], reverse=True
        )

        primary_type: ContentType = sorted_types[0][0]
        raw_confidence: float = sorted_types[0][1]
        confidence: float = min(max(raw_confidence, 0.0), 1.0)

        detected_entities: dict[str, list[str]] = {
            "urls": urls,
            "emails": emails,
            "phones": phones,
            "credit_cards": credit_cards,
            "addresses": addresses,
        }

        logger.debug(
            "content_classified",
            primary_type=primary_type.value,
            confidence=confidence,
            entity_counts={k: len(v) for k, v in detected_entities.items()},
        )

        return ClassificationResult(
            primary_type=primary_type,
            confidence=confidence,
            detected_types=sorted_types,
            detected_entities=detected_entities,
        )

    # ---------------------------------------------------------------------------
    # Entity detectors
    # ---------------------------------------------------------------------------

    def _detect_urls(self, content: str) -> list[str]:
        """Extract all HTTP(S) URLs from *content*."""
        return _URL_RE.findall(content)

    def _detect_emails(self, content: str) -> list[str]:
        """Extract all RFC-5322-ish email addresses from *content*."""
        return _EMAIL_RE.findall(content)

    def _detect_phones(self, content: str) -> list[str]:
        """Extract phone-number-like tokens from *content*.

        Post-filters candidates that are shorter than 7 digits to reduce
        false positives on plain numbers.
        """
        raw_matches: list[str] = _PHONE_RE.findall(content)
        # Keep only matches that contain at least 7 digits
        results: list[str] = []
        for match in raw_matches:
            digit_count: int = sum(1 for ch in match if ch.isdigit())
            if digit_count >= 7:
                results.append(match.strip())
        return results

    def _detect_credentials(self, content: str) -> list[str]:
        """Extract credit-card numbers from *content*."""
        return _CREDIT_CARD_RE.findall(content)

    def _detect_addresses(self, content: str) -> list[str]:
        """Extract US-style postal addresses from *content*."""
        return _ADDRESS_RE.findall(content)

    # ---------------------------------------------------------------------------
    # Code heuristic
    # ---------------------------------------------------------------------------

    def _is_code(self, content: str) -> float:
        """Return a 0.0 – 1.0 confidence that *content* is source code.

        Strategy: for each compiled pattern in ``_CODE_INDICATORS`` check
        whether *any* line in the content matches.  The final score is
        ``min(matching_indicator_count / 3, 1.0)`` so that 3 or more
        distinct indicator hits yield full confidence.
        """
        lines: list[str] = content.splitlines()
        matching_indicators: int = 0

        for pattern in _CODE_INDICATORS:
            for line in lines:
                if pattern.search(line):
                    matching_indicators += 1
                    break  # one hit per indicator is enough

        return min(matching_indicators / 3.0, 1.0)
