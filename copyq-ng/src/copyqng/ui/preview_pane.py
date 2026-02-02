"""Preview pane with rich rendering for multiple clipboard content types.

Supports plain text, Markdown, syntax-highlighted code (via Pygments),
base-64-encoded images (as QPixmap), clickable URLs, and structured data
(JSON / XML / YAML).  A toolbar at the top lets the user toggle between
rendered and raw views and copy the content to the clipboard.
"""

from __future__ import annotations

import base64
from typing import Any

from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QLabel,
    QStackedWidget,
    QPlainTextEdit,
    QTextBrowser,
    QPushButton,
    QHBoxLayout,
    QApplication,
    QSizePolicy,
)
from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QPixmap, QDesktopServices
import structlog

logger = structlog.get_logger(__name__)

# Stack indices
_IDX_BROWSER = 0   # QTextBrowser  – HTML / Markdown / code / URLs
_IDX_IMAGE = 1     # QLabel        – QPixmap
_IDX_PLAIN = 2     # QPlainTextEdit – raw text


class PreviewPane(QWidget):
    """Right-panel widget that renders a single clipboard item.

    ``show_item(item)`` dispatches to the correct renderer based on
    ``item["content_type"]``.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        # Widget references (populated by _setup_ui)
        self._stack: QStackedWidget | None = None
        self._browser: QTextBrowser | None = None
        self._image_label: QLabel | None = None
        self._plain_edit: QPlainTextEdit | None = None
        self._toggle_btn: QPushButton | None = None
        self._copy_btn: QPushButton | None = None

        # State
        self._current_item: dict[str, Any] = {}
        self._rendered_mode: bool = True  # True = rendered, False = raw

        self._setup_ui()
        logger.info("PreviewPane initialised")

    # ------------------------------------------------------------------
    # layout
    # ------------------------------------------------------------------

    def _setup_ui(self) -> None:
        """Build toolbar + stacked preview area."""
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(4)

        # --- Toolbar ----------------------------------------------------
        toolbar = QHBoxLayout()
        toolbar.setSpacing(6)
        toolbar.setContentsMargins(0, 0, 0, 0)

        self._toggle_btn = QPushButton("Raw", self)
        self._toggle_btn.setToolTip("Toggle raw / rendered view")
        self._toggle_btn.clicked.connect(self._toggle_view)

        self._copy_btn = QPushButton("Copy", self)
        self._copy_btn.setToolTip("Copy content to clipboard")
        self._copy_btn.clicked.connect(self._copy_content)

        toolbar.addWidget(self._toggle_btn)
        toolbar.addWidget(self._copy_btn)
        toolbar.addStretch()
        root.addLayout(toolbar)

        # --- Stacked widget ---------------------------------------------
        self._stack = QStackedWidget(self)

        # 0 – HTML / Markdown / code browser
        self._browser = QTextBrowser(self)
        self._browser.setOpenExternalLinks(True)
        self._stack.addWidget(self._browser)

        # 1 – Image label
        self._image_label = QLabel(self)
        self._image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._image_label.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self._stack.addWidget(self._image_label)

        # 2 – Plain-text editor (read-only)
        self._plain_edit = QPlainTextEdit(self)
        self._plain_edit.setReadOnly(True)
        self._stack.addWidget(self._plain_edit)

        root.addWidget(self._stack)

    # ------------------------------------------------------------------
    # public API
    # ------------------------------------------------------------------

    def show_item(self, item: dict[str, Any]) -> None:
        """Display a clipboard item.

        Parameters
        ----------
        item
            Dictionary with at least ``content`` and ``content_type``.
            Expected keys: content, content_type, source_app, created_at.
        """
        self._current_item = item
        self._rendered_mode = True
        self._toggle_btn.setText("Raw") if self._toggle_btn else None

        content_type: str = item.get("content_type", "text")
        content: str = str(item.get("content", ""))

        if content_type == "image":
            self._show_image(content)
        elif content_type == "code":
            self._show_code(content)
        elif content_type == "url":
            self._show_text(content, "url")
        elif content_type in ("json", "xml", "yaml"):
            self._show_structured(content, content_type)
        elif content_type == "markdown":
            self._show_markdown(content)
        elif content_type == "html":
            self._show_html(content)
        else:
            self._show_text(content, content_type)

        logger.debug("PreviewPane.show_item", content_type=content_type, length=len(content))

    def clear(self) -> None:
        """Reset the preview pane to an empty state."""
        self._current_item = {}
        if self._browser:
            self._browser.clear()
        if self._image_label:
            self._image_label.clear()
        if self._plain_edit:
            self._plain_edit.clear()
        if self._stack:
            self._stack.setCurrentIndex(_IDX_PLAIN)

    # ------------------------------------------------------------------
    # renderers
    # ------------------------------------------------------------------

    def _show_text(self, content: str, content_type: str) -> None:
        """Render plain text.  URLs become clickable links; plain text is
        auto-escaped to prevent accidental HTML injection."""
        if self._stack is None or self._browser is None:
            return

        if content_type == "url":
            # Wrap in a clickable anchor
            escaped = _escape_html(content.strip())
            html = (
                '<a href="{url}" style="color:#89b4fa; font-size:14px;">'
                "{url}</a>".format(url=escaped)
            )
            self._browser.setHtml(html)
        else:
            # Check for Markdown-like patterns
            if _looks_like_markdown(content):
                self._show_markdown(content)
                return
            # Plain text: wrap in <pre> for whitespace preservation
            self._browser.setHtml(
                '<pre style="white-space:pre-wrap; word-wrap:break-word;">'
                + _escape_html(content)
                + "</pre>"
            )

        self._stack.setCurrentIndex(_IDX_BROWSER)

    def _show_code(self, content: str) -> None:
        """Syntax-highlight using Pygments and display in the browser."""
        if self._stack is None or self._browser is None:
            return
        try:
            from pygments import highlight as pg_highlight
            from pygments.lexers import guess_lexer
            from pygments.formatters import HtmlFormatter

            lexer = guess_lexer(content)
            formatter = HtmlFormatter(
                nowrap=False,
                style="monokai",
                prestyles="margin:0; padding:8px; border-radius:4px;",
            )
            highlighted_html = pg_highlight(content, lexer, formatter)
            self._browser.setHtml(highlighted_html)
            logger.debug("PreviewPane: code highlighted", lexer=lexer.name)
        except ImportError:
            logger.warning("Pygments not installed; falling back to plain text")
            self._browser.setHtml(
                '<pre style="white-space:pre-wrap;">' + _escape_html(content) + "</pre>"
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Pygments highlight failed", error=str(exc))
            self._browser.setHtml(
                '<pre style="white-space:pre-wrap;">' + _escape_html(content) + "</pre>"
            )

        self._stack.setCurrentIndex(_IDX_BROWSER)

    def _show_image(self, image_data: str) -> None:
        """Decode a base-64 image string and display as a QPixmap."""
        if self._stack is None or self._image_label is None:
            return
        try:
            # Strip optional data-URI prefix
            raw = image_data
            if "," in raw and raw.startswith("data:"):
                raw = raw.split(",", 1)[1]
            decoded = base64.b64decode(raw)
            pixmap = QPixmap()
            loaded = pixmap.loadFromData(decoded)
            if loaded:
                self._image_label.setPixmap(
                    pixmap.scaled(
                        self._image_label.size(),
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
                logger.debug("PreviewPane: image displayed", size=pixmap.size())
            else:
                self._image_label.setText("[Could not decode image]")
        except Exception as exc:  # noqa: BLE001
            logger.warning("Image decode failed", error=str(exc))
            self._image_label.setText("[Image decode error]")

        self._stack.setCurrentIndex(_IDX_IMAGE)

    def _show_markdown(self, content: str) -> None:
        """Render Markdown to HTML via the ``markdown`` library."""
        if self._stack is None or self._browser is None:
            return
        try:
            import markdown

            html = markdown.markdown(
                content, extensions=["fenced_code", "tables", "toc"]
            )
            self._browser.setHtml(html)
            logger.debug("PreviewPane: markdown rendered")
        except ImportError:
            logger.warning("markdown library not installed; showing raw text")
            self._browser.setHtml(
                '<pre style="white-space:pre-wrap;">' + _escape_html(content) + "</pre>"
            )

        self._stack.setCurrentIndex(_IDX_BROWSER)

    def _show_html(self, content: str) -> None:
        """Display raw HTML directly in the browser widget."""
        if self._stack is None or self._browser is None:
            return
        self._browser.setHtml(content)
        self._stack.setCurrentIndex(_IDX_BROWSER)
        logger.debug("PreviewPane: raw HTML displayed")

    def _show_structured(self, content: str, fmt: str) -> None:
        """Pretty-print JSON / YAML / XML and syntax-highlight as code."""
        import json

        pretty = content
        if fmt == "json":
            try:
                pretty = json.dumps(json.loads(content), indent=2)
            except (json.JSONDecodeError, ValueError):
                pass  # fall through with original
        # Render as code (Pygments will pick the right lexer)
        self._show_code(pretty)

    def _show_pdf_preview(self, file_path: str) -> None:
        """Render the first page of a PDF using PyMuPDF (fitz).

        If PyMuPDF is not available the pane shows an informational label.
        """
        if self._stack is None or self._image_label is None:
            return
        try:
            import fitz  # type: ignore[import]  # PyMuPDF

            doc = fitz.open(file_path)
            page = doc[0]
            # Render at 2x resolution for sharpness
            pix = page.get_pixmap(dpi=(144, 144))
            image_bytes = pix.tobytes("png")
            doc.close()

            pixmap = QPixmap()
            pixmap.loadFromData(image_bytes)
            self._image_label.setPixmap(
                pixmap.scaled(
                    self._image_label.size(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
            logger.debug("PreviewPane: PDF first page rendered", path=file_path)
        except ImportError:
            self._image_label.setText("[PyMuPDF (fitz) not installed – PDF preview unavailable]")
            logger.warning("PyMuPDF not installed")
        except Exception as exc:  # noqa: BLE001
            self._image_label.setText(f"[PDF preview error: {exc}]")
            logger.warning("PDF preview failed", error=str(exc))

        self._stack.setCurrentIndex(_IDX_IMAGE)

    # ------------------------------------------------------------------
    # toolbar callbacks
    # ------------------------------------------------------------------

    def _toggle_view(self) -> None:
        """Switch between rendered and raw (plain-text) view."""
        self._rendered_mode = not self._rendered_mode
        if self._toggle_btn:
            self._toggle_btn.setText("Rendered" if not self._rendered_mode else "Raw")

        if not self._rendered_mode:
            # Show raw text
            raw = str(self._current_item.get("content", ""))
            if self._plain_edit:
                self._plain_edit.setPlainText(raw)
            if self._stack:
                self._stack.setCurrentIndex(_IDX_PLAIN)
        else:
            # Re-render
            if self._current_item:
                self.show_item(self._current_item)

    def _copy_content(self) -> None:
        """Copy the current item's raw content to the system clipboard."""
        content = str(self._current_item.get("content", ""))
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(content)
            logger.debug("PreviewPane: content copied to clipboard", length=len(content))


# ---------------------------------------------------------------------------
# module-level helpers
# ---------------------------------------------------------------------------


def _escape_html(text: str) -> str:
    """Minimal HTML escaping for safe embedding in HTML documents."""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#x27;")
    )


def _looks_like_markdown(text: str) -> bool:
    """Heuristic: return True when *text* contains common Markdown markers."""
    lines = text.split("\n")
    md_patterns = ("# ", "## ", "### ", "- ", "* ", "```", "**", "__", "[", "](")
    count = 0
    for line in lines[:40]:  # sample first 40 lines only
        stripped = line.strip()
        for pat in md_patterns:
            if stripped.startswith(pat) or pat in stripped:
                count += 1
                break
    # If at least 3 out of 40 lines match, treat as Markdown
    return count >= 3
