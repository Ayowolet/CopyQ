"""Main window for CopyQ-NG application."""

import sys
from typing import Optional

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QAction, QIcon, QKeySequence
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QMainWindow,
    QMenu,
    QMenuBar,
    QSplitter,
    QStatusBar,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from copyqng.config.settings import get_settings
from copyqng.core.clipboard_monitor import ClipboardMonitor
from copyqng.core.item_manager import get_item_manager
from copyqng.core.tab_manager import get_tab_manager
from copyqng.ui.clipboard_browser import ClipboardBrowser
from copyqng.ui.preview_pane import PreviewPane
from copyqng.ui.system_tray import SystemTray
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class MainWindow(QMainWindow):
    """Main application window."""

    def __init__(self) -> None:
        """Initialize main window."""
        super().__init__()

        self.settings = get_settings()
        self.item_manager = get_item_manager()
        self.tab_manager = get_tab_manager()
        self.clipboard_monitor = ClipboardMonitor()

        # System tray
        self.tray: Optional[SystemTray] = None

        # UI components
        self.browser: Optional[ClipboardBrowser] = None
        self.preview: Optional[PreviewPane] = None

        # Initialize UI
        self._setup_ui()
        self._create_menus()
        self._create_toolbar()
        self._create_statusbar()
        self._setup_connections()

        # Start clipboard monitoring
        self._start_monitoring()

        logger.info("main_window_initialized")

    def _setup_ui(self) -> None:
        """Set up the main UI layout."""
        self.setWindowTitle(f"CopyQ-NG v{self.settings.app_version}")
        self.setGeometry(100, 100, 1200, 800)

        # Central widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        # Main layout
        layout = QVBoxLayout(central_widget)
        layout.setContentsMargins(0, 0, 0, 0)

        # Splitter for browser and preview
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Clipboard browser
        self.browser = ClipboardBrowser()
        splitter.addWidget(self.browser)

        # Preview pane
        self.preview = PreviewPane()
        splitter.addWidget(self.preview)

        # Set splitter sizes (60/40 split)
        splitter.setSizes([720, 480])

        layout.addWidget(splitter)

    def _create_menus(self) -> None:
        """Create menu bar."""
        menubar = self.menuBar()

        # File menu
        file_menu = menubar.addMenu("&File")

        import_action = QAction("&Import from CopyQ...", self)
        import_action.setShortcut(QKeySequence("Ctrl+I"))
        import_action.triggered.connect(self._on_import)
        file_menu.addAction(import_action)

        export_action = QAction("&Export to JSON...", self)
        export_action.setShortcut(QKeySequence("Ctrl+E"))
        export_action.triggered.connect(self._on_export)
        file_menu.addAction(export_action)

        file_menu.addSeparator()

        settings_action = QAction("&Settings...", self)
        settings_action.setShortcut(QKeySequence("Ctrl+,"))
        settings_action.triggered.connect(self._on_settings)
        file_menu.addAction(settings_action)

        file_menu.addSeparator()

        exit_action = QAction("E&xit", self)
        exit_action.setShortcut(QKeySequence("Ctrl+Q"))
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        # Edit menu
        edit_menu = menubar.addMenu("&Edit")

        copy_action = QAction("&Copy", self)
        copy_action.setShortcut(QKeySequence.StandardKey.Copy)
        copy_action.triggered.connect(self._on_copy)
        edit_menu.addAction(copy_action)

        delete_action = QAction("&Delete", self)
        delete_action.setShortcut(QKeySequence.StandardKey.Delete)
        delete_action.triggered.connect(self._on_delete)
        edit_menu.addAction(delete_action)

        edit_menu.addSeparator()

        pin_action = QAction("&Pin Item", self)
        pin_action.setShortcut(QKeySequence("Ctrl+P"))
        pin_action.triggered.connect(self._on_pin)
        edit_menu.addAction(pin_action)

        favorite_action = QAction("Add to &Favorites", self)
        favorite_action.setShortcut(QKeySequence("Ctrl+F"))
        favorite_action.triggered.connect(self._on_favorite)
        edit_menu.addAction(favorite_action)

        # View menu
        view_menu = menubar.addMenu("&View")

        toggle_preview_action = QAction("Toggle &Preview", self)
        toggle_preview_action.setShortcut(QKeySequence("F9"))
        toggle_preview_action.setCheckable(True)
        toggle_preview_action.setChecked(True)
        toggle_preview_action.triggered.connect(self._on_toggle_preview)
        view_menu.addAction(toggle_preview_action)

        view_menu.addSeparator()

        theme_menu = view_menu.addMenu("&Theme")
        theme_menu.addAction("Dark").triggered.connect(lambda: self._on_theme_change("dark"))
        theme_menu.addAction("Light").triggered.connect(lambda: self._on_theme_change("light"))
        theme_menu.addAction("Auto").triggered.connect(lambda: self._on_theme_change("auto"))

        # Tools menu
        tools_menu = menubar.addMenu("&Tools")

        search_action = QAction("&Search...", self)
        search_action.setShortcut(QKeySequence.StandardKey.Find)
        search_action.triggered.connect(self._on_search)
        tools_menu.addAction(search_action)

        clear_action = QAction("&Clear History...", self)
        clear_action.triggered.connect(self._on_clear_history)
        tools_menu.addAction(clear_action)

        tools_menu.addSeparator()

        vault_action = QAction("&Vault...", self)
        vault_action.triggered.connect(self._on_vault)
        tools_menu.addAction(vault_action)

        # Help menu
        help_menu = menubar.addMenu("&Help")

        docs_action = QAction("&Documentation", self)
        docs_action.setShortcut(QKeySequence.StandardKey.HelpContents)
        docs_action.triggered.connect(self._on_docs)
        help_menu.addAction(docs_action)

        about_action = QAction("&About CopyQ-NG", self)
        about_action.triggered.connect(self._on_about)
        help_menu.addAction(about_action)

    def _create_toolbar(self) -> None:
        """Create toolbar."""
        toolbar = QToolBar("Main Toolbar")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        # Add actions to toolbar
        toolbar.addAction("Copy").triggered.connect(self._on_copy)
        toolbar.addAction("Delete").triggered.connect(self._on_delete)
        toolbar.addSeparator()
        toolbar.addAction("Pin").triggered.connect(self._on_pin)
        toolbar.addAction("Favorite").triggered.connect(self._on_favorite)
        toolbar.addSeparator()
        toolbar.addAction("Search").triggered.connect(self._on_search)

    def _create_statusbar(self) -> None:
        """Create status bar."""
        self.statusBar().showMessage("Ready")

    def _setup_connections(self) -> None:
        """Set up signal/slot connections."""
        if self.browser:
            self.browser.itemSelected.connect(self._on_item_selected)

    def _start_monitoring(self) -> None:
        """Start clipboard monitoring."""
        # Use QTimer for polling
        self.monitor_timer = QTimer()
        self.monitor_timer.timeout.connect(self._check_clipboard)
        self.monitor_timer.start(self.settings.clipboard_check_interval_ms)
        logger.info("clipboard_monitoring_started")

    def _check_clipboard(self) -> None:
        """Check for clipboard changes."""
        try:
            data, metadata = self.clipboard_monitor.get_clipboard_data()

            if data:
                # Check if content is different from last check
                if self.clipboard_monitor.has_clipboard_changed():
                    # Add to history
                    source_app = metadata.get("source_app")
                    item = self.item_manager.add_item(data, source_app=source_app)

                    if item and self.browser:
                        self.browser.refresh()
                        self.statusBar().showMessage(f"Added item #{item.id}", 3000)

        except Exception as e:
            logger.error("clipboard_check_failed", error=str(e), exc_info=True)

    def _on_item_selected(self, item_id: int) -> None:
        """Handle item selection."""
        if self.preview:
            self.preview.show_item(item_id)

    def _on_copy(self) -> None:
        """Copy selected item to clipboard."""
        if self.browser:
            self.browser.copy_selected()

    def _on_delete(self) -> None:
        """Delete selected item."""
        if self.browser:
            self.browser.delete_selected()

    def _on_pin(self) -> None:
        """Toggle pin on selected item."""
        if self.browser:
            self.browser.toggle_pin_selected()

    def _on_favorite(self) -> None:
        """Toggle favorite on selected item."""
        if self.browser:
            self.browser.toggle_favorite_selected()

    def _on_toggle_preview(self, checked: bool) -> None:
        """Toggle preview pane visibility."""
        if self.preview:
            self.preview.setVisible(checked)

    def _on_theme_change(self, theme: str) -> None:
        """Change application theme."""
        logger.info("theme_change_requested", theme=theme)
        self.statusBar().showMessage(f"Theme: {theme} (not yet implemented)", 3000)

    def _on_search(self) -> None:
        """Show search dialog."""
        logger.info("search_dialog_requested")
        self.statusBar().showMessage("Search dialog (not yet implemented)", 3000)

    def _on_clear_history(self) -> None:
        """Clear clipboard history."""
        logger.info("clear_history_requested")
        self.statusBar().showMessage("Clear history (not yet implemented)", 3000)

    def _on_vault(self) -> None:
        """Show vault dialog."""
        logger.info("vault_dialog_requested")
        self.statusBar().showMessage("Vault dialog (not yet implemented)", 3000)

    def _on_import(self) -> None:
        """Import from CopyQ."""
        logger.info("import_requested")
        self.statusBar().showMessage("Import dialog (not yet implemented)", 3000)

    def _on_export(self) -> None:
        """Export to JSON."""
        logger.info("export_requested")
        self.statusBar().showMessage("Export dialog (not yet implemented)", 3000)

    def _on_settings(self) -> None:
        """Show settings dialog."""
        logger.info("settings_dialog_requested")
        self.statusBar().showMessage("Settings dialog (not yet implemented)", 3000)

    def _on_docs(self) -> None:
        """Open documentation."""
        logger.info("docs_requested")
        self.statusBar().showMessage("Documentation (not yet implemented)", 3000)

    def _on_about(self) -> None:
        """Show about dialog."""
        from PyQt6.QtWidgets import QMessageBox

        QMessageBox.about(
            self,
            "About CopyQ-NG",
            f"<h2>CopyQ-NG v{self.settings.app_version}</h2>"
            "<p>Next Generation Clipboard Manager</p>"
            "<p>Built with PyQt6</p>"
            "<p>Copyright © 2026</p>"
            "<p>Licensed under GPL-3.0</p>",
        )

    def closeEvent(self, event) -> None:
        """Handle window close event."""
        # Stop monitoring
        if hasattr(self, "monitor_timer"):
            self.monitor_timer.stop()

        logger.info("main_window_closing")
        event.accept()


def run_gui() -> int:
    """Run the GUI application.

    Returns:
        Exit code
    """
    app = QApplication(sys.argv)
    app.setApplicationName("CopyQ-NG")
    app.setOrganizationName("CopyQ-NG")

    window = MainWindow()

    # Create and show system tray
    tray = SystemTray(window)
    window.tray = tray
    tray.show()

    # Show main window
    window.show()

    return app.exec()
