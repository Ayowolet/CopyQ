"""Unit tests for DuplicationDetector – exact, fuzzy, and normalised
duplicate detection."""

import pytest

from copyqng.intelligence.deduplication import DuplicationDetector, DuplicateMatch


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------


@pytest.fixture
def detector() -> DuplicationDetector:
    return DuplicationDetector()


# ---------------------------------------------------------------------------
# Hash computation
# ---------------------------------------------------------------------------


class TestComputeHash:
    def test_compute_hash_deterministic(self, detector: DuplicationDetector):
        """Same input always produces the same hash."""
        h1 = detector.compute_hash("hello world")
        h2 = detector.compute_hash("hello world")
        assert h1 == h2

    def test_compute_hash_different_content_different_hash(self, detector: DuplicationDetector):
        h1 = detector.compute_hash("aaa")
        h2 = detector.compute_hash("bbb")
        assert h1 != h2

    def test_compute_hash_returns_string(self, detector: DuplicationDetector):
        assert isinstance(detector.compute_hash("test"), str)

    def test_compute_hash_empty_string(self, detector: DuplicationDetector):
        """Empty string should still produce a valid (non-empty) hash."""
        h = detector.compute_hash("")
        assert isinstance(h, str)
        assert len(h) > 0


# ---------------------------------------------------------------------------
# Exact duplicate detection
# ---------------------------------------------------------------------------


class TestExactDuplicate:
    def test_is_exact_duplicate_true(self, detector: DuplicationDetector):
        hash_a = detector.compute_hash("duplicate content")
        hash_b = detector.compute_hash("duplicate content")
        assert detector.is_exact_duplicate(hash_a, hash_b) is True

    def test_is_exact_duplicate_false(self, detector: DuplicationDetector):
        hash_a = detector.compute_hash("content A")
        hash_b = detector.compute_hash("content B")
        assert detector.is_exact_duplicate(hash_a, hash_b) is False


# ---------------------------------------------------------------------------
# Fuzzy duplicate detection
# ---------------------------------------------------------------------------


class TestFuzzyDuplicates:
    def test_find_fuzzy_duplicates_finds_close_match(self, detector: DuplicationDetector):
        """'Hello World' and 'Hello Wrld' are close enough at a low threshold."""
        candidates = ["Hello Wrld", "Completely different text", "Nothing here"]
        matches = detector.find_fuzzy_duplicates("Hello World", candidates, threshold=0.7)
        # At least the close match should appear
        assert len(matches) >= 1
        matched_texts = [m.content if hasattr(m, "content") else m for m in matches]
        assert "Hello Wrld" in matched_texts

    def test_find_fuzzy_duplicates_respects_threshold(self, detector: DuplicationDetector):
        """With a very high threshold nothing should match."""
        candidates = ["Hello Wrld", "Hi there"]
        matches = detector.find_fuzzy_duplicates("Hello World", candidates, threshold=0.99)
        # "Hello Wrld" similarity < 0.99
        assert len(matches) == 0

    def test_find_fuzzy_duplicates_empty_candidates(self, detector: DuplicationDetector):
        matches = detector.find_fuzzy_duplicates("anything", [], threshold=0.5)
        assert matches == []


# ---------------------------------------------------------------------------
# Normalisation helpers
# ---------------------------------------------------------------------------


class TestNormalise:
    def test_normalise_strips_whitespace(self, detector: DuplicationDetector):
        assert detector.normalise("  hello  ") == "hello"

    def test_normalise_removes_punctuation(self, detector: DuplicationDetector):
        result = detector.normalise("hello, world!")
        assert "," not in result
        assert "!" not in result

    def test_normalise_collapses_spaces(self, detector: DuplicationDetector):
        result = detector.normalise("hello    world")
        assert "  " not in result
        # Should be "hello world"
        assert result == "hello world"

    def test_normalise_lowercases(self, detector: DuplicationDetector):
        assert detector.normalise("HeLLo WoRLd") == "hello world"


# ---------------------------------------------------------------------------
# Normalised duplicate detection
# ---------------------------------------------------------------------------


class TestNormalisedDuplicates:
    def test_find_normalised_duplicates_catches_formatting_diffs(self, detector: DuplicationDetector):
        """Items that differ only in casing / punctuation / whitespace are
        detected as normalised duplicates."""
        candidates = ["Hello, World!", "HELLO WORLD", "unrelated item"]
        matches = detector.find_normalised_duplicates("hello world", candidates)
        matched_texts = [m.content if hasattr(m, "content") else m for m in matches]
        assert "Hello, World!" in matched_texts or "HELLO WORLD" in matched_texts
        # "unrelated item" should NOT appear
        assert "unrelated item" not in matched_texts
