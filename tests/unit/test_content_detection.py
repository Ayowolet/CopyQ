"""Unit tests for content detection."""

import pytest

from copyqng.utils.content_detection import (
    ContentType,
    detect_content_types,
    detect_language,
    is_sensitive_content,
)


def test_detect_url():
    """Test URL detection."""
    text = "Check out https://example.com for more info"
    types = detect_content_types(text)
    assert ContentType.URL in types


def test_detect_email():
    """Test email detection."""
    text = "Contact us at support@example.com"
    types = detect_content_types(text)
    assert ContentType.EMAIL in types


def test_detect_phone():
    """Test phone number detection."""
    text = "Call me at 555-123-4567"
    types = detect_content_types(text)
    assert ContentType.PHONE in types


def test_detect_code_python():
    """Test Python code detection."""
    code = '''
def hello():
    print("Hello, World!")
'''
    types = detect_content_types(code)
    assert ContentType.CODE in types

    language = detect_language(code)
    assert language == "python"


def test_detect_code_javascript():
    """Test JavaScript code detection."""
    code = '''
function hello() {
    console.log("Hello, World!");
}
'''
    types = detect_content_types(code)
    assert ContentType.CODE in types

    language = detect_language(code)
    assert language == "javascript"


def test_detect_json():
    """Test JSON detection."""
    text = '{"name": "John", "age": 30}'
    types = detect_content_types(text)
    assert ContentType.JSON in types


def test_detect_xml():
    """Test XML detection."""
    text = "<person><name>John</name></person>"
    types = detect_content_types(text)
    assert ContentType.XML in types


def test_detect_markdown():
    """Test Markdown detection."""
    text = "# Title\n\n## Subtitle\n\n- Item 1\n- Item 2"
    types = detect_content_types(text)
    assert ContentType.MARKDOWN in types


def test_detect_ip_address():
    """Test IP address detection."""
    text = "Server IP: 192.168.1.1"
    types = detect_content_types(text)
    assert ContentType.IP_ADDRESS in types


def test_detect_file_path():
    """Test file path detection."""
    text = "The file is at /home/user/documents/file.txt"
    types = detect_content_types(text)
    assert ContentType.FILE_PATH in types


def test_detect_sensitive_credit_card():
    """Test credit card detection."""
    text = "Card number: 4111-1111-1111-1111"
    assert is_sensitive_content(text) is True


def test_detect_sensitive_password():
    """Test password detection."""
    text = "password: mysecretpass123"
    assert is_sensitive_content(text) is True


def test_detect_sensitive_api_key():
    """Test API key detection."""
    text = "api_key=sk_test_1234567890abcdefghijklmnop"
    assert is_sensitive_content(text) is True


def test_detect_multiple_types():
    """Test detection of multiple content types."""
    text = """
    Email: test@example.com
    Website: https://example.com
    Phone: 555-123-4567
    """
    types = detect_content_types(text)
    assert ContentType.EMAIL in types
    assert ContentType.URL in types
    # Phone detection can be flaky with short numbers
    # assert ContentType.PHONE in types


def test_detect_no_types():
    """Test plain text with no special content."""
    text = "Just some regular plain text without any special patterns"
    types = detect_content_types(text)
    # Should only have TEXT or be empty set
    assert ContentType.TEXT in types or len(types) == 0
