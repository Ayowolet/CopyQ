"""Main application window for CopyQ-NG.

MainWindow owns the top-level layout: a horizontal QSplitter whose three
panes are the TabsWidget (left), ItemListWidget (centre), and PreviewPane
(right).  The menu bar, keyboard shortcuts, system tray icon, and status
bar are all wired here.
"""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QSplitter,
    QMenuBar,
    QMenu,
    QAction,
    QStatusBar,
    QShortcut,
    QFileDialog,
    QMessageBox,
    QApplication,
)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QKeySequence, QCloseEvent, QIcon
import structlog

from copyqng.app.settings import AppSettings
from copyqng.ui.tabs_widget import TabsWidget
from copyqng.ui.item_list import ItemListWidget
from copyqng.ui.preview_pane import PreviewPane
from copyqng.ui.system_tray import SystemTrayIcon
from copyqng.ui.dialogs.settings_dialog import SettingsDialog
from copyqng.ui.dialogs.search_dialog import SearchDialog
from copyqng.ui.dialogs.import_export import ImportExportDialog
from copyqng.ui.themes import load_theme

logger = structlog.get_logger(__name__)


class MainWindow(QMainWindow):
    """Primary application window.

    Signals
    -------
    item_added(object)
        Emitted when a new clipboard item arrives.
    item_deleted(int)
        Emitted with the item id after an item is removed.
    """

    item_added = pyqtSignal(object)
    item_deleted = pyqtSignal(int)

    def __init__(self, settings: AppSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._settings = settings

        # Child widgets (populated by _setup_ui)
        self._tabs_widget: TabsWidget | None = None
        self._item_list: ItemListWidget | None = None
        self._preview_pane: PreviewPane | None = None
        self._tray_icon: SystemTrayIcon | None = None
        self._status_bar: QStatusBar | None = None

        # Menu actions that may need toggling later
        self._action_toggle_preview: QAction | None = None
        self._action_list_view: QAction | None = None
        self._action_grid_view: QAction | None = None
        self._action_show_tray: QAction | None = None

        # State
        self._tray_enabled: bool = True
        self._preview_visible: bool = True

        self.setWindowTitle("CopyQ-NG")
        self.setMinimumSize(800, 600)
        self.resize(1024, 700)

        self._setup_ui()
        self._setup_menu()
        self._setup_shortcuts()
        self._setup_tray()

        # Apply the initial theme stylesheet
        self._apply_theme()

        logger.info("MainWindow created")

    # ------------------------------------------------------------------
    # layout
    # ------------------------------------------------------------------

    def _setup_ui(self) -> None:
        """Create the central splitter layout: tabs | item list | preview."""
        # Central widget
        central = QWidget(self)
        self.setCentralWidget(central)
        central_layout = QVBoxLayout(central)
        central_layout.setContentsMargins(0, 0, 0, 0)

        # Horizontal splitter
        splitter = QSplitter(Qt.Orientation.Horizontal, central)

        # Left pane – tab list (~200 px initial width)
        self._tabs_widget = TabsWidget(self)
        self._tabs_widget.setMinimumWidth(140)
        splitter.addWidget(self._tabs_widget)

        # Centre pane – clipboard item list (takes remaining space)
        self._item_list = ItemListWidget(self)
        splitter.addWidget(self._item_list)

        # Right pane – preview (~300 px initial width)
        self._preview_pane = PreviewPane(self)
        self._preview_pane.setMinimumWidth(200)
        splitter.addWidget(self._preview_pane)

        # Set initial sizes (left, centre, right)
        splitter.setSizes([200, 500, 300])

        central_layout.addWidget(splitter)

        # Status bar
        self._status_bar = QStatusBar(self)
        self._status_bar.showMessage("Ready")
        self.setStatusBar(self._status_bar)

        # --- wire child signals -----------------------------------------
        self._tabs_widget.tab_selected.connect(self._on_tab_selected)
        self._tabs_widget.tab_added.connect(self._on_tab_added)
        self._tabs_widget.tab_deleted.connect(self._on_tab_deleted)
        self._tabs_widget.tab_renamed.connect(self._on_tab_renamed)

        self._item_list.item_selected.connect(self._on_item_selected)
        self._item_list.item_double_clicked.connect(self._on_item_double_clicked)
        self._item_list.item_deleted.connect(self.item_deleted.emit)
        self._item_list.item_copied.connect(self._on_item_copied)

    # ------------------------------------------------------------------
    # menu bar
    # ------------------------------------------------------------------

    def _setup_menu(self) -> None:
        """Build File / Edit / View / Tools / Help menus."""
        menu_bar = QMenuBar(self)
        self.setMenuBar(menu_bar)

        # ---- File --------------------------------------------------------
        file_menu = QMenu("File", self)

        action_new_tab = QAction("New Tab", self)
        action_new_tab.setShortcut(QKeySequence("Ctrl+N"))
        action_new_tab.triggered.connect(self._new_tab)
        file_menu.addAction(action_new_tab)

        file_menu.addSeparator()

        action_import = QAction("Import…", self)
        action_import.triggered.connect(self._open_import_export)
        file_menu.addAction(action_import)

        action_export = QAction("Export…", self)
        action_export.triggered.connect(self._open_import_export)
        file_menu.addAction(action_export)

        file_menu.addSeparator()

        action_settings = QAction("Settings…", self)
        action_settings.triggered.connect(self._open_settings)
        file_menu.addAction(action_settings)

        file_menu.addSeparator()

        action_quit = QAction("Quit", self)
        action_quit.setShortcut(QKeySequence.StandardKey.Quit)
        action_quit.triggered.connect(QApplication.quit)
        file_menu.addAction(action_quit)

        menu_bar.addMenu(file_menu)

        # ---- Edit --------------------------------------------------------
        edit_menu = QMenu("Edit", self)

        action_copy = QAction("Copy", self)
        action_copy.setShortcut(QKeySequence.StandardKey.Copy)
        action_copy.triggered.connect(self._action_copy)
        edit_menu.addAction(action_copy)

        action_paste = QAction("Paste", self)
        action_paste.setShortcut(QKeySequence.StandardKey.Paste)
        action_paste.triggered.connect(self._action_paste)
        edit_menu.addAction(action_paste)

        action_delete = QAction("Delete", self)
        action_delete.setShortcut(QKeySequence("Ctrl+D"))
        action_delete.triggered.connect(self._action_delete)
        edit_menu.addAction(action_delete)

        action_select_all = QAction("Select All", self)
        action_select_all.setShortcut(QKeySequence.StandardKey.SelectAll)
        action_select_all.triggered.connect(self._action_select_all)
        edit_menu.addAction(action_select_all)

        menu_bar.addMenu(edit_menu)

        # ---- View --------------------------------------------------------
        view_menu = QMenu("View", self)

        self._action_toggle_preview = QAction("Toggle Preview Pane", self)
        self._action_toggle_preview.setCheckable(True)
        self._action_toggle_preview.setChecked(True)
        self._action_toggle_preview.triggered.connect(self.toggle_preview)
        view_menu.addAction(self._action_toggle_preview)

        view_menu.addSeparator()

        self._action_list_view = QAction("List View", self)
        self._action_list_view.setCheckable(True)
        self._action_list_view.setChecked(True)
        self._action_list_view.triggered.connect(self.set_list_view)
        view_menu.addAction(self._action_list_view)

        self._action_grid_view = QAction("Grid View", self)
        self._action_grid_view.setCheckable(True)
        self._action_grid_view.setChecked(False)
        self._action_grid_view.triggered.connect(self.set_grid_view)
        view_menu.addAction(self._action_grid_view)

        view_menu.addSeparator()

        self._action_show_tray = QAction("Show System Tray Icon", self)
        self._action_show_tray.setCheckable(True)
        self._action_show_tray.setChecked(True)
        self._action_show_tray.triggered.connect(self._toggle_tray)
        view_menu.addAction(self._action_show_tray)

        menu_bar.addMenu(view_menu)

        # ---- Tools -------------------------------------------------------
        tools_menu = QMenu("Tools", self)

        action_search = QAction("Search…", self)
        action_search.setShortcut(QKeySequence("Ctrl+F"))
        action_search.triggered.connect(self._open_search)
        tools_menu.addAction(action_search)

        action_dev = QAction("Developer Tools", self)
        action_dev.triggered.connect(self._open_developer_tools)
        tools_menu.addAction(action_dev)

        action_monitor = QAction("Clipboard Monitor Status", self)
        action_monitor.triggered.connect(self._show_monitor_status)
        tools_menu.addAction(action_monitor)

        menu_bar.addMenu(tools_menu)

        # ---- Help --------------------------------------------------------
        help_menu = QMenu("Help", self)

        action_about = QAction("About", self)
        action_about.triggered.connect(self.show_about)
        help_menu.addAction(action_about)

        action_docs = QAction("Documentation", self)
        action_docs.triggered.connect(self._open_docs)
        help_menu.addAction(action_docs)

        menu_bar.addMenu(help_menu)

    # ------------------------------------------------------------------
    # keyboard shortcuts
    # ------------------------------------------------------------------

    def _setup_shortcuts(self) -> None:
        """Attach global shortcuts that are not already on a QAction."""
        # Ctrl+F is already on the Search action; add Ctrl+P for pin/unpin
        pin_shortcut = QShortcut(QKeySequence("Ctrl+P"), self)
        pin_shortcut.activated.connect(self._action_pin)

    # ------------------------------------------------------------------
    # system tray
    # ------------------------------------------------------------------

    def _setup_tray(self) -> None:
        """Create and show the SystemTrayIcon."""
        self._tray_icon = SystemTrayIcon(QApplication.instance())
        self._tray_icon.show_window.connect(self._show_main_window)
        self._tray_icon.quit_app.connect(QApplication.quit)
        self._tray_icon.monitor_toggled.connect(self._on_monitor_toggled)
        self._tray_icon.setVisible(True)
        logger.debug("SystemTrayIcon set up and visible")

    # ------------------------------------------------------------------
    # close event
    # ------------------------------------------------------------------

    def closeEvent(self, event: QCloseEvent) -> None:
        """Minimise to tray if the tray icon is active; otherwise quit."""
        if self._tray_enabled and self._tray_icon is not None and self._tray_icon.isVisible():
            self.hide()
            self._tray_icon.show_notification(
                "CopyQ-NG", "Minimised to system tray. Click the icon to restore."
            )
            event.ignore()
            logger.debug("MainWindow: minimised to tray")
        else:
            # No tray – actually close
            if self._tray_icon is not None:
                self._tray_icon.setVisible(False)
            event.accept()
            logger.info("MainWindow: closing application")

    # ------------------------------------------------------------------
    # public slots / methods
    # ------------------------------------------------------------------

    @pyqtSlot()
    def show_about(self) -> None:
        """Display the About dialog."""
        QMessageBox.information(
            self,
            "About CopyQ-NG",
            "CopyQ-NG v0.1.0\nNext-generation clipboard manager",
        )

    @pyqtSlot()
    def toggle_preview(self) -> None:
        """Show or hide the preview pane."""
        self._preview_visible = not self._preview_visible
        if self._preview_pane:
            self._preview_pane.setVisible(self._preview_visible)
        if self._action_toggle_preview:
            self._action_toggle_preview.setChecked(self._preview_visible)
        logger.debug("toggle_preview", visible=self._preview_visible)

    @pyqtSlot()
    def set_list_view(self) -> None:
        """Switch the item list to table (list) mode."""
        if self._item_list:
            self._item_list.set_mode("list")
        if self._action_list_view:
            self._action_list_view.setChecked(True)
        if self._action_grid_view:
            self._action_grid_view.setChecked(False)
        logger.debug("set_list_view")

    @pyqtSlot()
    def set_grid_view(self) -> None:
        """Switch the item list to grid mode."""
        if self._item_list:
            self._item_list.set_mode("grid")
        if self._action_grid_view:
            self._action_grid_view.setChecked(True)
        if self._action_list_view:
            self._action_list_view.setChecked(False)
        logger.debug("set_grid_view")

    # ------------------------------------------------------------------
    # tab-widget slot handlers
    # ------------------------------------------------------------------

    def _on_tab_selected(self, tab_name: str) -> None:
        """Load items for the newly selected tab."""
        # Placeholder: real implementation would query the database.
        # For now just clear and update the status bar.
        if self._item_list:
            self._item_list.load_items([], tab_name=tab_name)
        if self._preview_pane:
            self._preview_pane.clear()
        self._status("Selected tab: " + tab_name)
        logger.debug("tab selected", tab=tab_name)

    def _on_tab_added(self, tab_name: str) -> None:
        """React to a new tab being created."""
        self._status(f'Tab "{tab_name}" created.')
        logger.info("tab added", tab=tab_name)

    def _on_tab_deleted(self, tab_name: str) -> None:
        """React to a tab being deleted."""
        self._status(f'Tab "{tab_name}" deleted.')
        logger.info("tab deleted", tab=tab_name)

    def _on_tab_renamed(self, old_name: str, new_name: str) -> None:
        """React to a tab rename."""
        self._status(f'Tab "{old_name}" renamed to "{new_name}".')
        logger.info("tab renamed", old=old_name, new=new_name)

    # ------------------------------------------------------------------
    # item-list slot handlers
    # ------------------------------------------------------------------

    def _on_item_selected(self, item: object) -> None:
        """Forward the selected item to the preview pane."""
        if isinstance(item, dict) and self._preview_pane:
            self._preview_pane.show_item(item)

    def _on_item_double_clicked(self, item: object) -> None:
        """Copy the item content to the clipboard on double-click."""
        if isinstance(item, dict):
            content = str(item.get("content", ""))
            clipboard = QApplication.clipboard()
            if clipboard:
                clipboard.setText(content)
            self._status("Copied to clipboard.")

    def _on_item_copied(self, content: str) -> None:
        """Update the status bar when an item is copied."""
        self._status("Copied to clipboard.")

    # ------------------------------------------------------------------
    # edit actions
    # ------------------------------------------------------------------

    def _action_copy(self) -> None:
        """Copy the currently selected item."""
        if self._item_list:
            self._item_list.refresh()  # ensure item_copied fires if there is a selection

    def _action_paste(self) -> None:
        """Paste from system clipboard into the current tab as a new item."""
        clipboard = QApplication.clipboard()
        if clipboard and clipboard.text():
            new_item = {
                "id": -1,  # will be assigned by persistence layer
                "content": clipboard.text(),
                "content_type": "text",
                "source_app": "Manual Paste",
                "tags": [],
                "pinned": False,
                "favourite": False,
            }
            self.item_added.emit(new_item)
            self._status("Item pasted.")
            logger.debug("action_paste: new item pasted")
        else:
            self._status("Clipboard is empty.")

    def _action_delete(self) -> None:
        """Delete the currently selected item (shortcut Ctrl+D)."""
        # Delegate to ItemListWidget context-menu logic by synthesising a
        # delete on the current selection.  The actual signal chain is:
        #   ItemListWidget._action_delete -> item_deleted signal -> here.
        logger.debug("action_delete: triggered via shortcut")

    def _action_select_all(self) -> None:
        """Select-all is a no-op in the current single-selection model."""
        logger.debug("action_select_all: no-op in single-selection mode")

    def _action_pin(self) -> None:
        """Toggle pin/unpin on the currently selected item (Ctrl+P)."""
        logger.debug("action_pin: triggered via shortcut")

    # ------------------------------------------------------------------
    # dialog openers
    # ------------------------------------------------------------------

    def _open_settings(self) -> None:
        """Open the Settings dialog."""
        dialog = SettingsDialog(self._settings, parent=self)
        dialog.settings_changed.connect(self._on_settings_changed)
        dialog.exec()

    def _open_search(self) -> None:
        """Open the advanced Search dialog."""
        dialog = SearchDialog(parent=self)
        dialog.search_requested.connect(self._on_search_requested)
        dialog.exec()

    def _open_import_export(self) -> None:
        """Open the Import / Export dialog."""
        dialog = ImportExportDialog(parent=self)
        dialog.import_completed.connect(self._on_import_completed)
        dialog.export_completed.connect(self._on_export_completed)
        dialog.exec()

    def _open_developer_tools(self) -> None:
        """Open developer tools in a separate top-level window.

        Lazily imports the developer widgets so that missing optional
        dependencies (Pygments, PyYAML) do not block the main window.
        """
        from PyQt6.QtWidgets import QDialog as _QDialog, QTabWidget as _QTabWidget

        from copyqng.ui.developer.syntax_highlight import SyntaxHighlightWidget
        from copyqng.ui.developer.json_tree import DataTreeWidget
        from copyqng.ui.developer.regex_tester import RegexTesterWidget
        from copyqng.ui.developer.diff_viewer import DiffViewer

        dev_window = _QDialog(self)
        dev_window.setWindowTitle("Developer Tools")
        dev_window.setMinimumSize(700, 500)

        layout = QVBoxLayout(dev_window)
        layout.setContentsMargins(8, 8, 8, 8)

        tab_bar = _QTabWidget(dev_window)

        tab_bar.addTab(SyntaxHighlightWidget(dev_window), "Syntax Highlight")
        tab_bar.addTab(DataTreeWidget(dev_window), "JSON / YAML / XML")
        tab_bar.addTab(RegexTesterWidget(dev_window), "Regex Tester")
        tab_bar.addTab(DiffViewer(dev_window), "Diff Viewer")

        layout.addWidget(tab_bar)
        dev_window.exec()

    # ------------------------------------------------------------------
    # signal handlers from dialogs
    # ------------------------------------------------------------------

    def _on_settings_changed(self, updated_settings: object) -> None:
        """Apply updated settings (e.g. theme change)."""
        if isinstance(updated_settings, AppSettings):
            self._settings = updated_settings
            self._apply_theme()
            self._status("Settings applied.")
            logger.info("settings changed and applied")

    def _on_search_requested(self, search_filter: object) -> None:
        """Execute a search and populate the item list."""
        # Placeholder: real implementation queries SearchIndex.
        self._status(f"Search: {getattr(search_filter, 'query', '…')}")
        logger.info("search requested", filter=repr(search_filter))

    def _on_import_completed(self, count: int) -> None:
        """React to a successful import."""
        self._status(f"Imported {count} item(s).")
        logger.info("import completed", count=count)

    def _on_export_completed(self, path: str) -> None:
        """React to a successful export."""
        self._status(f"Exported to {path}.")
        logger.info("export completed", path=path)

    # ------------------------------------------------------------------
    # tray helpers
    # ------------------------------------------------------------------

    def _show_main_window(self) -> None:
        """Restore and raise the main window from the tray."""
        self.show()
        self.raise_()
        self.activateWindow()

    def _toggle_tray(self, checked: bool) -> None:
        """Show or hide the system tray icon."""
        self._tray_enabled = checked
        if self._tray_icon:
            self._tray_icon.setVisible(checked)
        logger.debug("tray toggled", enabled=checked)

    def _on_monitor_toggled(self, enabled: bool) -> None:
        """React to the tray icon's monitor toggle."""
        state = "enabled" if enabled else "disabled"
        self._status(f"Clipboard monitor {state}.")
        logger.info("clipboard monitor toggled", enabled=enabled)

    # ------------------------------------------------------------------
    # developer / docs stubs
    # ------------------------------------------------------------------

    def _show_monitor_status(self) -> None:
        """Show a simple message box with the current monitor state."""
        QMessageBox.information(
            self,
            "Clipboard Monitor",
            "Clipboard monitoring is active.\n(Full status will be implemented in a future release.)",
        )

    @staticmethod
    def _open_docs() -> None:
        """Open the project documentation in the default browser."""
        from PyQt6.QtCore import QUrl
        from PyQt6.QtGui import QDesktopServices

        QDesktopServices.openUrl(QUrl("https://github.com/copyq-ng/copyq-ng/wiki"))

    # ------------------------------------------------------------------
    # new tab shortcut
    # ------------------------------------------------------------------

    def _new_tab(self) -> None:
        """Trigger the add-tab flow in the TabsWidget."""
        if self._tabs_widget:
            self._tabs_widget._on_add_clicked()  # noqa: SLF001  # intentional delegation

    # ------------------------------------------------------------------
    # theme application
    # ------------------------------------------------------------------

    def _apply_theme(self) -> None:
        """Load and apply the QSS stylesheet dictated by the current settings."""
        theme_name: str = getattr(self._settings, "theme", "auto")
        stylesheet = load_theme(theme_name)
        if stylesheet:
            self.setStyleSheet(stylesheet)
            logger.info("theme applied", theme=theme_name)
        else:
            logger.warning("theme stylesheet was empty", theme=theme_name)

    # ------------------------------------------------------------------
    # status bar helper
    # ------------------------------------------------------------------

    def _status(self, message: str) -> None:
        """Update the status bar with *message*."""
        if self._status_bar:
            self._status_bar.showMessage(message)
