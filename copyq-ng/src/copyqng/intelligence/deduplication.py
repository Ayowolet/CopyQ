"""Duplicate and near-duplicate detection for clipboard items."""
from __future__ import annotations

import hashlib
import re
import string
from rapidfuzz import fuzz, process
import structlog

logger = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# Match descriptor
# ---------------------------------------------------------------------------

class DuplicateMatch:
    """Represents a potential duplicate pair.

    Attributes:
        item_id:      The ID of the item being checked.
        candidate_id: The ID of the candidate that matched.
        score:        Similarity on a 0.0 – 100.0 scale (rapidfuzz convention).
        match_type:   One of ``"exact"``, ``"fuzzy"``, or ``"normalized"``.
    """

    __slots__ = ("item_id", "candidate_id", "score", "match_type")

    def __init__(self, item_id: int, candidate_id: int, score: float, match_type: str) -> None:
        self.item_id: int = item_id
        self.candidate_id: int = candidate_id
        self.score: float = score
        self.match_type: str = match_type

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"DuplicateMatch(item_id={self.item_id}, candidate_id={self.candidate_id}, "
            f"score={self.score:.2f}, match_type={self.match_type!r})"
        )


# ---------------------------------------------------------------------------
# Detector
# ---------------------------------------------------------------------------

# Pre-compiled pattern used by normalise() to collapse runs of whitespace.
_WHITESPACE_RE: re.Pattern[str] = re.compile(r"\s+")

# Character set to strip during normalisation.
_PUNCTUATION: set[str] = set(string.punctuation)


class DuplicationDetector:
    """Detects exact and fuzzy duplicates among clipboard items.

    Attributes:
        _threshold: Minimum rapidfuzz score (0 – 100) to consider a match.
    """

    def __init__(self, threshold: float = 85.0) -> None:
        self._threshold: float = threshold

    # -----------------------------------------------------------------
    # Exact duplicate helpers
    # -----------------------------------------------------------------

    @staticmethod
    def compute_hash(content: str) -> str:
        """Return the SHA-256 hex-digest of *content* encoded as UTF-8.

        This is the canonical fingerprint used for O(1) exact-duplicate
        lookup in the database.
        """
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    def is_exact_duplicate(self, content: str, existing_hash: str) -> bool:
        """Return ``True`` when the SHA-256 of *content* equals *existing_hash*."""
        return self.compute_hash(content) == existing_hash

    # -----------------------------------------------------------------
    # Fuzzy duplicate detection
    # -----------------------------------------------------------------

    def find_fuzzy_duplicates(
        self,
        content: str,
        candidates: list[tuple[int, str]],
        limit: int = 5,
    ) -> list[DuplicateMatch]:
        """Find fuzzy matches for *content* among *candidates*.

        Uses ``rapidfuzz.process.extract`` on the raw candidate strings.

        Args:
            content:    The reference string to match against.
            candidates: List of ``(item_id, text)`` pairs from the database.
            limit:      Maximum number of results to return.

        Returns:
            A list of :class:`DuplicateMatch` objects sorted by descending
            score, each with ``match_type="fuzzy"``.
        """
        if not candidates or not content:
            return []

        # rapidfuzz.process.extract expects an iterable of strings as
        # *choices*.  We maintain a parallel id-map so we can recover the
        # original item_id for each match.
        choice_texts: list[str] = [text for _, text in candidates]
        id_map: dict[int, int] = {idx: item_id for idx, (item_id, _) in enumerate(candidates)}

        # extract returns list of (matched_string, score, index)
        raw_results: list[tuple[str, float, int]] = process.extract(
            content,
            choice_texts,
            scorer=fuzz.ratio,
            limit=limit,
            score_cutoff=self._threshold,
        )

        matches: list[DuplicateMatch] = []
        for _matched_text, score, choice_index in raw_results:
            candidate_id: int = id_map[choice_index]
            matches.append(
                DuplicateMatch(
                    item_id=-1,          # caller does not yet know "our" id; convention
                    candidate_id=candidate_id,
                    score=score,
                    match_type="fuzzy",
                )
            )

        logger.debug(
            "fuzzy_duplicates_found",
            candidate_count=len(candidates),
            match_count=len(matches),
            threshold=self._threshold,
        )
        return matches

    # -----------------------------------------------------------------
    # Normalised duplicate detection
    # -----------------------------------------------------------------

    def normalise(self, text: str) -> str:
        """Normalise *text* for comparison.

        Steps applied in order:
        1. Strip leading / trailing whitespace.
        2. Lower-case.
        3. Collapse all internal whitespace runs to a single space.
        4. Remove every character that is in Python's ``string.punctuation``.
        """
        text = text.strip().lower()
        text = _WHITESPACE_RE.sub(" ", text)
        text = "".join(ch for ch in text if ch not in _PUNCTUATION)
        return text

    def find_normalised_duplicates(
        self,
        content: str,
        candidates: list[tuple[int, str]],
        limit: int = 5,
    ) -> list[DuplicateMatch]:
        """Find duplicates after normalisation.

        Both *content* and every candidate string are passed through
        :meth:`normalise` before scoring.  This catches duplicates that differ
        only in capitalisation, punctuation, or whitespace.

        Args:
            content:    The reference string.
            candidates: List of ``(item_id, text)`` pairs.
            limit:      Maximum number of results to return.

        Returns:
            A list of :class:`DuplicateMatch` objects sorted by descending
            score, each with ``match_type="normalized"``.
        """
        if not candidates or not content:
            return []

        normalised_content: str = self.normalise(content)
        normalised_candidates: list[tuple[int, str]] = [
            (item_id, self.normalise(text)) for item_id, text in candidates
        ]

        choice_texts: list[str] = [text for _, text in normalised_candidates]
        id_map: dict[int, int] = {
            idx: item_id for idx, (item_id, _) in enumerate(normalised_candidates)
        }

        raw_results: list[tuple[str, float, int]] = process.extract(
            normalised_content,
            choice_texts,
            scorer=fuzz.ratio,
            limit=limit,
            score_cutoff=self._threshold,
        )

        matches: list[DuplicateMatch] = []
        for _matched_text, score, choice_index in raw_results:
            candidate_id: int = id_map[choice_index]
            matches.append(
                DuplicateMatch(
                    item_id=-1,
                    candidate_id=candidate_id,
                    score=score,
                    match_type="normalized",
                )
            )

        logger.debug(
            "normalised_duplicates_found",
            candidate_count=len(candidates),
            match_count=len(matches),
            threshold=self._threshold,
        )
        return matches
