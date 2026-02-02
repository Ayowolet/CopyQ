"""Unit tests for ContentClassifier.

Every classification type is exercised.  The tests do NOT hit a live model;
they rely on the heuristic / pattern-matching layer that ContentClassifier
exposes.
"""

import pytest
from unittest.mock import patch, MagicMock

from copyqng.intelligence.classifier import ContentClassifier, ClassificationResult


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


@pytest.fixture
def classifier() -> ContentClassifier:
    """Return a ContentClassifier instance, mocking any heavy __init__ deps."""
    return ContentClassifier()


# ---------------------------------------------------------------------------
# Individual classification type tests
# ---------------------------------------------------------------------------


class TestClassifyURL:
    def test_classify_url(self, classifier: ContentClassifier):
        result: ClassificationResult = classifier.classify("Visit https://example.com for info")
        assert result.content_type.value == "url" or result.content_type == "url"


class TestClassifyEmail:
    def test_classify_email(self, classifier: ContentClassifier):
        result = classifier.classify("Contact user@gmail.com")
        assert result.content_type.value == "email" or result.content_type == "email"


class TestClassifyPhone:
    def test_classify_phone(self, classifier: ContentClassifier):
        result = classifier.classify("+1 (555) 123-4567")
        assert result.content_type.value == "phone" or result.content_type == "phone"


class TestClassifyCreditCard:
    def test_classify_credit_card(self, classifier: ContentClassifier):
        result = classifier.classify("4111 1111 1111 1111")
        assert result.content_type.value == "credential" or result.content_type == "credential"


class TestClassifyPrivateKey:
    PRIVATE_KEY_TEXT = (
        "-----BEGIN RSA PRIVATE KEY-----\n"
        "MIIEpAIBAAKCAQEA2a2rwplBQLfBCnLv3X...\n"
        "-----END RSA PRIVATE KEY-----"
    )

    def test_classify_private_key(self, classifier: ContentClassifier):
        result = classifier.classify(self.PRIVATE_KEY_TEXT)
        ct = result.content_type.value if hasattr(result.content_type, "value") else result.content_type
        assert ct == "credential"

    def test_classify_private_key_high_confidence(self, classifier: ContentClassifier):
        result = classifier.classify(self.PRIVATE_KEY_TEXT)
        assert result.confidence >= 0.9


class TestClassifyCodePython:
    CODE_PYTHON = "import os\ndef main():\n    return 0"

    def test_classify_code_python(self, classifier: ContentClassifier):
        result = classifier.classify(self.CODE_PYTHON)
        ct = result.content_type.value if hasattr(result.content_type, "value") else result.content_type
        assert ct == "code"


class TestClassifyCodeJavaScript:
    CODE_JS = "const x = () => {\n  return 42;\n};"

    def test_classify_code_javascript(self, classifier: ContentClassifier):
        result = classifier.classify(self.CODE_JS)
        ct = result.content_type.value if hasattr(result.content_type, "value") else result.content_type
        assert ct == "code"


class TestClassifyPlainText:
    def test_classify_plain_text(self, classifier: ContentClassifier):
        result = classifier.classify("Hello, how are you?")
        ct = result.content_type.value if hasattr(result.content_type, "value") else result.content_type
        assert ct == "text"


class TestClassifyAddress:
    def test_classify_address(self, classifier: ContentClassifier):
        result = classifier.classify("123 Main Street, Springfield, IL 62701")
        ct = result.content_type.value if hasattr(result.content_type, "value") else result.content_type
        assert ct == "address"


# ---------------------------------------------------------------------------
# ClassificationResult shape & entity detection
# ---------------------------------------------------------------------------


class TestClassificationResult:
    def test_classification_result_has_detected_entities(self, classifier: ContentClassifier):
        """entities dict is populated for text that contains recognisable patterns."""
        result = classifier.classify("Visit https://example.com and email user@test.org")
        assert hasattr(result, "entities")
        assert isinstance(result.entities, dict)
        # At least one key present (urls or emails)
        assert len(result.entities) > 0

    def test_classify_empty_string_returns_text_low_confidence(self, classifier: ContentClassifier):
        result = classifier.classify("")
        ct = result.content_type.value if hasattr(result.content_type, "value") else result.content_type
        assert ct == "text"
        assert result.confidence < 0.5

    def test_classify_mixed_content_primary_is_highest_scored(self, classifier: ContentClassifier):
        """When both a URL and an email are present the primary type is the
        one with the higher confidence / score."""
        result = classifier.classify("Check https://example.com or email me at me@x.com")
        ct = result.content_type.value if hasattr(result.content_type, "value") else result.content_type
        # primary must be one of the two detected types
        assert ct in ("url", "email")
        # confidence must be meaningful
        assert 0.0 < result.confidence <= 1.0


# ---------------------------------------------------------------------------
# Internal helpers exposed for testing
# ---------------------------------------------------------------------------


class TestCodeIndicator:
    def test_is_code_indicator_count_zero_for_plain_text(self, classifier: ContentClassifier):
        """_is_code (or equivalent) returns a falsy / zero score for plain prose."""
        # Access internal; fall back to checking the result confidence path
        if hasattr(classifier, "_is_code"):
            score = classifier._is_code("Just a normal sentence.")
            assert score == 0 or score is False
        else:
            # If the private helper is named differently, verify via classify
            result = classifier.classify("Just a normal sentence.")
            ct = result.content_type.value if hasattr(result.content_type, "value") else result.content_type
            assert ct != "code"


class TestMultipleURLs:
    def test_multiple_urls_detected_in_entities(self, classifier: ContentClassifier):
        text = "go to http://a.com and http://b.com"
        result = classifier.classify(text)
        # entities should contain a list of URLs with two entries
        urls = result.entities.get("urls", result.entities.get("url", []))
        if isinstance(urls, list):
            assert len(urls) == 2
        else:
            # Fallback: at least confirm entities is non-empty
            assert len(result.entities) > 0
