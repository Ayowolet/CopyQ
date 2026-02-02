"""Unit tests for URLSanitizer – tracking-parameter removal, batch
sanitisation, and URL extraction from prose."""

import pytest

from copyqng.security.sanitizer import URLSanitizer


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------


@pytest.fixture
def sanitizer() -> URLSanitizer:
    """Default URLSanitizer with the standard tracking-parameter set."""
    return URLSanitizer()


# ---------------------------------------------------------------------------
# Single-URL sanitisation
# ---------------------------------------------------------------------------


class TestSanitiseSingleURL:
    def test_sanitise_removes_utm_params(self, sanitizer: URLSanitizer):
        """utm_source is stripped; the non-tracking 'page' param survives."""
        dirty = "https://example.com?utm_source=twitter&page=1"
        clean = sanitizer.sanitise(dirty)
        assert "utm_source" not in clean
        assert "page=1" in clean

    def test_sanitise_removes_fbclid(self, sanitizer: URLSanitizer):
        dirty = "https://example.com?fbclid=AbCdEf123&ref=home"
        clean = sanitizer.sanitise(dirty)
        assert "fbclid" not in clean
        assert "ref=home" in clean

    def test_sanitise_removes_gclid(self, sanitizer: URLSanitizer):
        dirty = "https://example.com?gclid=xyz789&sort=date"
        clean = sanitizer.sanitise(dirty)
        assert "gclid" not in clean
        assert "sort=date" in clean

    def test_sanitise_preserves_non_tracking_params(self, sanitizer: URLSanitizer):
        url = "https://example.com?q=hello&lang=en"
        clean = sanitizer.sanitise(url)
        assert "q=hello" in clean
        assert "lang=en" in clean

    def test_sanitise_no_query_string_unchanged(self, sanitizer: URLSanitizer):
        url = "https://example.com/page"
        assert sanitizer.sanitise(url) == url

    def test_sanitise_all_params_tracking_returns_clean_url(self, sanitizer: URLSanitizer):
        """When every query-param is a tracking param, the result has no query string."""
        dirty = "https://example.com?utm_source=fb&utm_medium=social&utm_campaign=launch"
        clean = sanitizer.sanitise(dirty)
        assert "?" not in clean or clean.endswith("?")
        # The base URL must remain
        assert clean.startswith("https://example.com")


# ---------------------------------------------------------------------------
# Batch sanitisation
# ---------------------------------------------------------------------------


class TestSanitiseBatch:
    def test_sanitise_batch(self, sanitizer: URLSanitizer):
        urls = [
            "https://a.com?utm_source=x",
            "https://b.com?fbclid=abc&keep=1",
            "https://c.com/clean",
        ]
        results = sanitizer.sanitise_batch(urls)
        assert len(results) == 3
        assert "utm_source" not in results[0]
        assert "fbclid" not in results[1]
        assert "keep=1" in results[1]
        assert results[2] == "https://c.com/clean"


# ---------------------------------------------------------------------------
# Invalid / edge-case URLs
# ---------------------------------------------------------------------------


class TestSanitiseEdgeCases:
    def test_sanitise_invalid_url_returns_unchanged(self, sanitizer: URLSanitizer):
        """A non-URL string is returned as-is rather than crashing."""
        bad = "not a url at all"
        assert sanitizer.sanitise(bad) == bad

    def test_sanitise_empty_string(self, sanitizer: URLSanitizer):
        assert sanitizer.sanitise("") == ""


# ---------------------------------------------------------------------------
# URL extraction from prose + sanitisation
# ---------------------------------------------------------------------------


class TestExtractAndSanitise:
    def test_extract_urls_and_sanitise_from_text(self, sanitizer: URLSanitizer):
        """URLs embedded in prose are extracted AND sanitised."""
        text = "Check out https://example.com?utm_source=news&id=42 and also https://other.com?fbclid=abc"
        results = sanitizer.extract_urls_and_sanitise(text)
        assert len(results) == 2
        for url in results:
            assert "utm_source" not in url
            assert "fbclid" not in url
        # id=42 is a non-tracking param and must survive
        assert any("id=42" in u for u in results)


# ---------------------------------------------------------------------------
# Custom tracking params via constructor
# ---------------------------------------------------------------------------


class TestCustomTrackingParams:
    def test_extra_params_in_constructor(self):
        """Supplying extra tracking param names at construction time causes
        them to be stripped alongside the defaults."""
        custom = URLSanitizer(extra_tracking_params=["mytracker", "ref_id"])
        dirty = "https://example.com?mytracker=abc&ref_id=7&keep=yes"
        clean = custom.sanitise(dirty)
        assert "mytracker" not in clean
        assert "ref_id" not in clean
        assert "keep=yes" in clean
