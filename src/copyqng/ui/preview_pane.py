"""Preview pane for displaying clipboard item content."""

from typing import Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QLabel,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from copyqng.storage.repositories import ItemRepository
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class PreviewPane(QWidget):
    """Widget for previewing clipboard item content."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Initialize preview pane.

        Args:
            parent: Parent widget
        """
        super().__init__(parent)

        # UI components
        self.text_view: Optional[QTextEdit] = None
        self.header_label: Optional[QLabel] = None

        self._setup_ui()

    def _setup_ui(self) -> None:
        """Set up the UI."""
        layout = QVBoxLayout(self)

        # Header
        self.header_label = QLabel("Preview")
        self.header_label.setStyleSheet("font-weight: bold; padding: 5px;")
        layout.addWidget(self.header_label)

        # Text view
        self.text_view = QTextEdit()
        self.text_view.setReadOnly(True)
        self.text_view.setPlaceholderText("Select an item to preview")
        layout.addWidget(self.text_view)

    def show_item(self, item_id: int) -> None:
        """Show item in preview.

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

                # Try to display text content
                if "text/plain" in item_data:
                    text = item_data["text/plain"].decode("utf-8", errors="ignore")
                    self.text_view.setPlainText(text)

                    # Update header
                    self.header_label.setText(
                        f"Preview - Item #{item_id} ({len(text)} chars)"
                    )

                elif "text/html" in item_data:
                    html = item_data["text/html"].decode("utf-8", errors="ignore")
                    self.text_view.setHtml(html)
                    self.header_label.setText(f"Preview - Item #{item_id} (HTML)")

                else:
                    # Show MIME types
                    mime_types = ", ".join(item_data.keys())
                    self._show_info(
                        f"Item #{item_id}\n\nAvailable MIME types:\n{mime_types}\n\n"
                        "Text preview not available for this content type."
                    )

                logger.debug("preview_updated", item_id=item_id)

        except Exception as e:
            logger.error("preview_failed", error=str(e), exc_info=True)
            self._show_error(f"Error loading preview: {e}")

    def _show_error(self, message: str) -> None:
        """Show error message.

        Args:
            message: Error message
        """
        self.header_label.setText("Preview - Error")
        self.text_view.setPlainText(message)

    def _show_info(self, message: str) -> None:
        """Show info message.

        Args:
            message: Info message
        """
        self.text_view.setPlainText(message)

    def clear(self) -> None:
        """Clear preview."""
        self.header_label.setText("Preview")
        self.text_view.clear()
