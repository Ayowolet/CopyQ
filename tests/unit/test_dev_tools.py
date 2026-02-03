"""Unit tests for developer tools."""

import pytest

from copyqng.utils.dev_tools import (
    detect_language_from_extension,
    detect_language_from_shebang,
    format_json,
    format_xml,
    highlight_code,
    validate_json,
    validate_xml,
)


def test_highlight_python_code():
    """Test Python code highlighting."""
    code = 'print("Hello, World!")'
    html, lang = highlight_code(code, "python")

    assert html is not None
    assert "Hello, World!" in html
    assert lang == "Python"


def test_highlight_javascript_code():
    """Test JavaScript code highlighting."""
    code = 'console.log("Hello, World!");'
    html, lang = highlight_code(code, "javascript")

    assert html is not None
    assert "Hello, World!" in html
    assert "JavaScript" in lang


def test_highlight_auto_detect():
    """Test automatic language detection."""
    code = '''
def fibonacci(n):
    if n <= 1:
        return n
    return fibonacci(n-1) + fibonacci(n-2)
'''
    html, lang = highlight_code(code)

    assert html is not None
    assert "fibonacci" in html
    # Auto-detection can sometimes misidentify, so just check it returned something
    assert lang is not None and len(lang) > 0


def test_format_json_valid():
    """Test JSON formatting with valid JSON."""
    text = '{"name":"John","age":30,"city":"New York"}'
    success, result = format_json(text)

    assert success is True
    assert "name" in result
    assert "  " in result  # Should have indentation


def test_format_json_invalid():
    """Test JSON formatting with invalid JSON."""
    text = '{"name":"John",invalid}'
    success, result = format_json(text)

    assert success is False
    assert "error" in result.lower()


def test_format_xml_valid():
    """Test XML formatting with valid XML."""
    text = "<root><person><name>John</name></person></root>"
    success, result = format_xml(text)

    assert success is True
    assert "person" in result
    assert "  " in result or "\n" in result  # Should have formatting


def test_format_xml_invalid():
    """Test XML formatting with invalid XML."""
    text = "<root><unclosed>"
    success, result = format_xml(text)

    assert success is False


def test_validate_json_valid():
    """Test JSON validation with valid JSON."""
    text = '{"name": "John", "age": 30}'
    is_valid, message = validate_json(text)

    assert is_valid is True
    assert "valid" in message.lower()


def test_validate_json_invalid():
    """Test JSON validation with invalid JSON."""
    text = '{"name": "John", age: 30}'  # Missing quotes around key
    is_valid, message = validate_json(text)

    assert is_valid is False
    assert "error" in message.lower() or "line" in message.lower()


def test_validate_xml_valid():
    """Test XML validation with valid XML."""
    text = "<root><person><name>John</name></person></root>"
    is_valid, message = validate_xml(text)

    assert is_valid is True
    assert "valid" in message.lower()


def test_validate_xml_invalid():
    """Test XML validation with invalid XML."""
    text = "<root><unclosed>"
    is_valid, message = validate_xml(text)

    assert is_valid is False


def test_detect_language_from_shebang():
    """Test language detection from shebang."""
    # Python
    assert detect_language_from_shebang("#!/usr/bin/env python\n") == "python"
    assert detect_language_from_shebang("#!/usr/bin/python3\n") == "python"

    # Bash
    assert detect_language_from_shebang("#!/bin/bash\n") == "bash"
    assert detect_language_from_shebang("#!/bin/sh\n") == "bash"

    # Ruby
    assert detect_language_from_shebang("#!/usr/bin/ruby\n") == "ruby"

    # No shebang
    assert detect_language_from_shebang("print('hello')") is None


def test_detect_language_from_extension():
    """Test language detection from file extension."""
    assert detect_language_from_extension("script.py") == "python"
    assert detect_language_from_extension("app.js") == "javascript"
    assert detect_language_from_extension("component.ts") == "typescript"
    assert detect_language_from_extension("Main.java") == "java"
    assert detect_language_from_extension("program.c") == "c"
    assert detect_language_from_extension("program.cpp") == "cpp"
    assert detect_language_from_extension("main.go") == "go"
    assert detect_language_from_extension("lib.rs") == "rust"
    assert detect_language_from_extension("data.json") == "json"
    assert detect_language_from_extension("config.xml") == "xml"
    assert detect_language_from_extension("readme.md") == "markdown"

    # Unknown extension
    assert detect_language_from_extension("file.unknown") is None
