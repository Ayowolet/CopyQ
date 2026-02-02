"""Syntax-highlighting preview widget using Pygments.

Exposes a language selector (QComboBox) populated from all available
Pygments lexers and a read-only QPlainTextEdit that renders the
highlighted code as HTML inside a QTextBrowser.
"""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QPlainTextEdit,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QTextEdit,
)
from PyQt6.QtGui import QFont
import structlog

logger = structlog.get_logger(__name__)

try:
    from pygments import highlight as pg_highlight
    from pygments.lexers import get_all_lexers, get_lexer_by_name, guess_lexer
    from pygments.formatters import HtmlFormatter

    _PYGMENTS_AVAILABLE = True
except ImportError:  # pragma: no cover
    _PYGMENTS_AVAILABLE = False
    logger.warning("Pygments is not installed – syntax highlighting unavailable")


def _all_lexer_names() -> list[str]:
    """Return a sorted list of every lexer name Pygments knows about."""
    if not _PYGMENTS_AVAILABLE:
        return []
    # get_all_lexers() yields (name, aliases, filenames, mimetypes)
    return sorted({name for name, _a, _f, _m in get_all_lexers()})


class SyntaxHighlightWidget(QWidget):
    """Displays code with syntax highlighting and a language selector.

    Call :py:meth:`set_code` to populate the widget.  When *language* is
    ``None`` Pygments attempts to guess the lexer from the source text.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._language_combo: QComboBox | None = None
        self._output: QTextEdit | None = None
        self._setup_ui()
        logger.info("SyntaxHighlightWidget initialised")

    # ------------------------------------------------------------------
    # layout
    # ------------------------------------------------------------------

    def _setup_ui(self) -> None:
        """Toolbar (label + combo) on top; HTML output editor below."""
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(6)

        # --- Language selector ------------------------------------------
        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(8)

        lang_label = QLabel("Language:")
        top_row.addWidget(lang_label)

        self._language_combo = QComboBox(self)
        self._language_combo.addItem("Auto-detect")
        self._language_combo.addItems(_all_lexer_names())
        self._language_combo.currentTextChanged.connect(self._on_language_changed)
        top_row.addWidget(self._language_combo)
        top_row.addStretch()

        root.addLayout(top_row)

        # --- Output (read-only rich-text editor) ------------------------
        self._output = QTextEdit(self)
        self._output.setReadOnly(True)
        self._output.setAcceptDrops(False)
        monospace = QFont("Courier New", 13)
        monospace.setStyleHint(QFont.StyleHint.Monospace)
        self._output.setFont(monospace)
        root.addWidget(self._output)

        # Keep a reference to the raw code so we can re-highlight on
        # language change.
        self._raw_code: str = ""

    # ------------------------------------------------------------------
    # public API
    # ------------------------------------------------------------------

    def set_code(self, code: str, language: str | None = None) -> None:
        """Set the code to display and optionally force a language.

        Parameters
        ----------
        code
            Source code string.
        language
            Pygments lexer name (e.g. ``"Python"``).  When ``None`` the
            lexer is guessed automatically and the combo box is set to
            "Auto-detect".
        """
        self._raw_code = code

        if language is not None:
            # Try to find the combo entry; fall back to Auto-detect
            idx = self._language_combo.findText(language) if self._language_combo else -1
            if idx >= 0 and self._language_combo:
                self._language_combo.setCurrentIndex(idx)
            else:
                if self._language_combo:
                    self._language_combo.setCurrentIndex(0)
                language = None

        # Perform highlighting
        lexer_name: str | None = language
        if lexer_name is None:
            lexer_name = None  # trigger auto-detect path in _highlight
        html = self._highlight(code, lexer_name)
        if self._output:
            self._output.setHtml(html)

        logger.debug("SyntaxHighlightWidget.set_code", length=len(code), language=language)

    # ------------------------------------------------------------------
    # private helpers
    # ------------------------------------------------------------------

    def _highlight(self, code: str, lexer_name: str | None) -> str:
        """Return an HTML-highlighted code string.

        Parameters
        ----------
        code
            Raw source text.
        lexer_name
            Pygments lexer name or ``None`` to auto-detect.

        Returns
        -------
        str
            Full HTML fragment (Pygments-generated).
        """
        if not _PYGMENTS_AVAILABLE:
            # Graceful degradation
            return '<pre style="white-space:pre-wrap;">' + _escape(code) + "</pre>"

        try:
            if lexer_name is None:
                lexer = guess_lexer(code)
                logger.debug("auto-detected lexer", name=lexer.name)
            else:
                lexer = get_lexer_by_name(lexer_name)
        except Exception as exc:  # noqa: BLE001
            logger.warning("lexer lookup failed, falling back to Text", error=str(exc))
            lexer = get_lexer_by_name("text")

        formatter = HtmlFormatter(
            nowrap=False,
            style="monokai",
            prestyles=(
                "margin:0; padding:10px; border-radius:6px; "
                "background:#272822; color:#f8f8f2; font-size:13px;"
            ),
        )
        return pg_highlight(code, lexer, formatter)

    def _on_language_changed(self, text: str) -> None:
        """Re-highlight when the user picks a different language."""
        if not self._raw_code:
            return
        lang: str | None = None if text == "Auto-detect" else text
        html = self._highlight(self._raw_code, lang)
        if self._output:
            self._output.setHtml(html)
        logger.debug("SyntaxHighlightWidget: language changed", language=text)


def _escape(text: str) -> str:
    """Minimal HTML escaping."""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
