"""Enhanced preview pane with syntax highlighting and advanced rendering."""

from typing import Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QLabel,
    QStackedWidget,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from copyqng.storage.repositories import ItemRepository
from copyqng.utils.dev_tools import (
    highlight_code,
    validate_json,
    validate_xml,
)
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class EnhancedPreviewPane(QWidget):
    """Enhanced preview pane with syntax highlighting."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Initialize enhanced preview pane.

        Args:
            parent: Parent widget
        """
        super().__init__(parent)

        # UI components
        self.header_label: Optional[QLabel] = None
        self.content_stack: Optional[QStackedWidget] = None
        self.text_view: Optional[QTextEdit] = None
        self.html_view: Optional[QTextBrowser] = None

        self._setup_ui()

    def _setup_ui(self) -> None:
        """Set up the UI."""
        layout = QVBoxLayout(self)

        # Header
        self.header_label = QLabel("Enhanced Preview")
        self.header_label.setStyleSheet("font-weight: bold; padding: 5px;")
        layout.addWidget(self.header_label)

        # Stacked widget for different view types
        self.content_stack = QStackedWidget()

        # Plain text view
        self.text_view = QTextEdit()
        self.text_view.setReadOnly(True)
        self.text_view.setPlaceholderText("Select an item to preview")
        self.content_stack.addWidget(self.text_view)

        # HTML view (for highlighted code, rendered HTML, etc.)
        self.html_view = QTextBrowser()
        self.html_view.setReadOnly(True)
        self.html_view.setOpenExternalLinks(True)
        self.content_stack.addWidget(self.html_view)

        layout.addWidget(self.content_stack)

    def show_item(self, item_id: int) -> None:
        """Show item with enhanced preview.

        Args:
            item_id: Item ID to show
        """
        try:
            with ItemRepository() as repo:
                # Get item
                item = repo.get_by_id(item_id)
                if not item:
                    self._show_error("Item not found")
                    return

                # Get item data
                item_data = repo.get_item_data(item_id)

                if not item_data:
                    self._show_error("No data available")
                    return

                # Handle different content types
                if "text/plain" in item_data:
                    self._show_text_content(item_id, item_data["text/plain"])

                elif "text/html" in item_data:
                    html = item_data["text/html"].decode("utf-8", errors="ignore")
                    self.html_view.setHtml(html)
                    self.content_stack.setCurrentWidget(self.html_view)
                    self.header_label.setText(f"Preview - Item #{item_id} (HTML)")

                else:
                    # Show MIME types
                    mime_types = ", ".join(item_data.keys())
                    self._show_info(
                        f"Item #{item_id}\n\nAvailable MIME types:\n{mime_types}\n\n"
                        "Text preview not available for this content type."
                    )

                logger.debug("enhanced_preview_updated", item_id=item_id)

        except Exception as e:
            logger.error("enhanced_preview_failed", error=str(e), exc_info=True)
            self._show_error(f"Error loading preview: {e}")

    def _show_text_content(self, item_id: int, content_bytes: bytes) -> None:
        """Show text content with syntax highlighting if applicable.

        Args:
            item_id: Item ID
            content_bytes: Text content as bytes
        """
        text = content_bytes.decode("utf-8", errors="ignore")

        # Check if it's JSON
        is_valid_json, json_msg = validate_json(text)

        if is_valid_json:
            # Highlight as JSON
            highlighted, lang = highlight_code(text, "json")
            self.html_view.setHtml(highlighted)
            self.content_stack.setCurrentWidget(self.html_view)
            self.header_label.setText(f"Preview - Item #{item_id} (JSON - {json_msg})")
            return

        # Check if it's XML
        is_valid_xml, xml_msg = validate_xml(text)

        if is_valid_xml:
            # Highlight as XML
            highlighted, lang = highlight_code(text, "xml")
            self.html_view.setHtml(highlighted)
            self.content_stack.setCurrentWidget(self.html_view)
            self.header_label.setText(f"Preview - Item #{item_id} (XML - {xml_msg})")
            return

        # Check if it looks like code (has indentation or common patterns)
        if self._looks_like_code(text):
            # Try to highlight with auto-detection
            try:
                highlighted, lang = highlight_code(text)
                self.html_view.setHtml(highlighted)
                self.content_stack.setCurrentWidget(self.html_view)
                self.header_label.setText(f"Preview - Item #{item_id} ({lang})")
                return
            except Exception:
                # Fall through to plain text
                pass

        # Show as plain text
        self.text_view.setPlainText(text)
        self.content_stack.setCurrentWidget(self.text_view)
        self.header_label.setText(f"Preview - Item #{item_id} ({len(text)} chars)")

    def _looks_like_code(self, text: str) -> bool:
        """Check if text looks like code.

        Args:
            text: Text to check

        Returns:
            True if looks like code
        """
        # Check for common code patterns
        code_indicators = [
            "def ",
            "function ",
            "class ",
            "import ",
            "const ",
            "let ",
            "var ",
            "public ",
            "private ",
            "#include",
            "package ",
        ]

        text_lower = text.lower()

        for indicator in code_indicators:
            if indicator in text_lower:
                return True

        # Check for significant indentation
        lines = text.split("\n")
        indented_lines = sum(1 for line in lines if line.startswith((" ", "\t")))

        if indented_lines > len(lines) * 0.3:  # More than 30% indented
            return True

        return False

    def _show_error(self, message: str) -> None:
        """Show error message.

        Args:
            message: Error message
        """
        self.header_label.setText("Preview - Error")
        self.text_view.setPlainText(message)
        self.content_stack.setCurrentWidget(self.text_view)

    def _show_info(self, message: str) -> None:
        """Show info message.

        Args:
            message: Info message
        """
        self.text_view.setPlainText(message)
        self.content_stack.setCurrentWidget(self.text_view)

    def clear(self) -> None:
        """Clear preview."""
        self.header_label.setText("Enhanced Preview")
        self.text_view.clear()
        self.html_view.clear()
        self.content_stack.setCurrentWidget(self.text_view)
