"""Developer tools for code highlighting, formatting, and validation."""

import json
import subprocess
import xml.dom.minidom
from typing import Optional, Tuple

from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name, guess_lexer
from pygments.util import ClassNotFound

from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


def highlight_code(code: str, language: Optional[str] = None) -> Tuple[str, str]:
    """Highlight code with syntax coloring.

    Args:
        code: Source code to highlight
        language: Language name (python, javascript, etc.) or None to auto-detect

    Returns:
        Tuple of (highlighted_html, detected_language)
    """
    try:
        # Get lexer
        if language:
            try:
                lexer = get_lexer_by_name(language)
            except ClassNotFound:
                # Fall back to auto-detect
                lexer = guess_lexer(code)
        else:
            lexer = guess_lexer(code)

        # Highlight with HTML formatter
        formatter = HtmlFormatter(
            style="monokai",
            noclasses=True,
            linenos=False,
        )

        highlighted = highlight(code, lexer, formatter)
        detected_lang = lexer.name

        logger.debug("code_highlighted", language=detected_lang)

        return highlighted, detected_lang

    except Exception as e:
        logger.error("code_highlight_failed", error=str(e))
        # Return plain text as fallback
        return f"<pre>{code}</pre>", "unknown"


def format_python(code: str) -> Tuple[bool, str]:
    """Format Python code using black.

    Args:
        code: Python code to format

    Returns:
        Tuple of (success, formatted_code_or_error_message)
    """
    try:
        result = subprocess.run(
            ["black", "-"],
            input=code.encode("utf-8"),
            capture_output=True,
            timeout=5,
        )

        if result.returncode == 0:
            formatted = result.stdout.decode("utf-8")
            logger.debug("python_code_formatted")
            return True, formatted
        else:
            error = result.stderr.decode("utf-8")
            logger.warning("python_format_failed", error=error)
            return False, error

    except FileNotFoundError:
        return False, "black not installed (pip install black)"
    except Exception as e:
        logger.error("python_format_error", error=str(e))
        return False, str(e)


def format_json(text: str, indent: int = 2) -> Tuple[bool, str]:
    """Format JSON with indentation.

    Args:
        text: JSON text to format
        indent: Indentation level

    Returns:
        Tuple of (success, formatted_json_or_error_message)
    """
    try:
        parsed = json.loads(text)
        formatted = json.dumps(parsed, indent=indent, sort_keys=False)
        logger.debug("json_formatted")
        return True, formatted

    except json.JSONDecodeError as e:
        logger.warning("json_format_failed", error=str(e))
        return False, f"JSON error at line {e.lineno}: {e.msg}"
    except Exception as e:
        logger.error("json_format_error", error=str(e))
        return False, str(e)


def format_xml(text: str) -> Tuple[bool, str]:
    """Format XML with indentation.

    Args:
        text: XML text to format

    Returns:
        Tuple of (success, formatted_xml_or_error_message)
    """
    try:
        dom = xml.dom.minidom.parseString(text)
        formatted = dom.toprettyxml(indent="  ")

        # Remove extra blank lines
        lines = [line for line in formatted.split("\n") if line.strip()]
        formatted = "\n".join(lines)

        logger.debug("xml_formatted")
        return True, formatted

    except Exception as e:
        logger.error("xml_format_error", error=str(e))
        return False, str(e)


def validate_json(text: str) -> Tuple[bool, str]:
    """Validate JSON syntax.

    Args:
        text: JSON text to validate

    Returns:
        Tuple of (is_valid, error_message_or_success)
    """
    try:
        json.loads(text)
        return True, "Valid JSON"

    except json.JSONDecodeError as e:
        return False, f"JSON error at line {e.lineno}, column {e.colno}: {e.msg}"
    except Exception as e:
        return False, str(e)


def validate_xml(text: str) -> Tuple[bool, str]:
    """Validate XML syntax.

    Args:
        text: XML text to validate

    Returns:
        Tuple of (is_valid, error_message_or_success)
    """
    try:
        xml.dom.minidom.parseString(text)
        return True, "Valid XML"

    except Exception as e:
        return False, str(e)


def generate_diff(text1: str, text2: str, format: str = "unified") -> str:
    """Generate diff between two texts.

    Args:
        text1: Original text
        text2: Modified text
        format: Diff format ("unified" or "side-by-side")

    Returns:
        Diff output
    """
    try:
        import difflib

        if format == "unified":
            # Unified diff
            diff = difflib.unified_diff(
                text1.splitlines(keepends=True),
                text2.splitlines(keepends=True),
                fromfile="original",
                tofile="modified",
            )

            return "".join(diff)

        else:
            # Side-by-side diff (HTML)
            diff = difflib.HtmlDiff()
            html = diff.make_file(
                text1.splitlines(),
                text2.splitlines(),
                fromdesc="Original",
                todesc="Modified",
            )

            return html

    except Exception as e:
        logger.error("diff_generation_failed", error=str(e))
        return f"Error generating diff: {e}"


def detect_language_from_shebang(code: str) -> Optional[str]:
    """Detect programming language from shebang line.

    Args:
        code: Source code

    Returns:
        Language name or None
    """
    if not code.startswith("#!"):
        return None

    first_line = code.split("\n")[0].lower()

    language_map = {
        "python": "python",
        "bash": "bash",
        "sh": "bash",
        "ruby": "ruby",
        "perl": "perl",
        "php": "php",
        "node": "javascript",
    }

    for keyword, language in language_map.items():
        if keyword in first_line:
            return language

    return None


def detect_language_from_extension(filename: str) -> Optional[str]:
    """Detect programming language from file extension.

    Args:
        filename: File name with extension

    Returns:
        Language name or None
    """
    ext_map = {
        ".py": "python",
        ".js": "javascript",
        ".ts": "typescript",
        ".java": "java",
        ".c": "c",
        ".cpp": "cpp",
        ".h": "c",
        ".hpp": "cpp",
        ".go": "go",
        ".rs": "rust",
        ".rb": "ruby",
        ".php": "php",
        ".sh": "bash",
        ".sql": "sql",
        ".json": "json",
        ".xml": "xml",
        ".html": "html",
        ".css": "css",
        ".md": "markdown",
        ".yaml": "yaml",
        ".yml": "yaml",
    }

    for ext, language in ext_map.items():
        if filename.endswith(ext):
            return language

    return None
