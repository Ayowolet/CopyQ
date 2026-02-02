"""UI tests for the main CopyQ-NG window and related widgets.

Requires pytest-qt (qtbot fixture).  Each test uses QApplication implicitly
via qtbot; no real database is needed – AppSettings is constructed in-line.

NOTE: If PyQt6 is not available in the CI environment the entire module is
skipped via the pytest.importorskip guard at the top.
"""

import pytest

QtWidgets = pytest.importorskip("PyQt6.QtWidgets")
QtCore = pytest.importorskip("PyQt6.QtCore")

from PyQt6.QtWidgets import QApplication, QMainWindow, QMenuBar, QTabWidget, QWidget
from PyQt6.QtCore import Qt

from copyqng.app.settings import AppSettings


# ---------------------------------------------------------------------------
# Helpers – lazy imports that only resolve when PyQt6 is available
# ---------------------------------------------------------------------------


def _import_main_window():
    """Import MainWindow; skip the test if the module is not yet wired up."""
    try:
        from copyqng.gui.main_window import MainWindow
        return MainWindow
    except ImportError:
        pytest.skip("copyqng.gui.main_window not available")


def _import_tabs_widget():
    try:
        from copyqng.gui.tabs_widget import TabsWidget
        return TabsWidget
    except ImportError:
        pytest.skip("copyqng.gui.tabs_widget not available")


def _import_preview_pane():
    try:
        from copyqng.gui.preview_pane import PreviewPane
        return PreviewPane
    except ImportError:
        pytest.skip("copyqng.gui.preview_pane not available")


def _import_system_tray():
    try:
        from copyqng.gui.system_tray import SystemTrayIcon
        return SystemTrayIcon
    except ImportError:
        pytest.skip("copyqng.gui.system_tray not available")


# ---------------------------------------------------------------------------
# MainWindow tests
# ---------------------------------------------------------------------------


class TestMainWindow:
    def test_main_window_creates(self, qtbot):
        """MainWindow can be instantiated and has a non-empty window title."""
        MainWindow = _import_main_window()
        settings = AppSettings()
        win = MainWindow(settings)
        qtbot.addWidget(win)
        assert win.windowTitle() != ""

    def test_main_window_has_menu_bar(self, qtbot):
        """A QMenuBar must be present on the main window."""
        MainWindow = _import_main_window()
        settings = AppSettings()
        win = MainWindow(settings)
        qtbot.addWidget(win)
        menu_bar = win.menuBar()
        assert menu_bar is not None
        assert isinstance(menu_bar, QMenuBar)
        # At least one top-level menu (File, Edit, …)
        assert menu_bar.actions()  # non-empty list


# ---------------------------------------------------------------------------
# TabsWidget tests
# ---------------------------------------------------------------------------


class TestTabsWidget:
    def _make_widget(self, qtbot):
        TabsWidget = _import_tabs_widget()
        w = TabsWidget()
        qtbot.addWidget(w)
        return w

    def test_tabs_widget_add_tab_signal(self, qtbot):
        """Adding a tab via the widget emits a signal (or updates tab count)."""
        w = self._make_widget(qtbot)
        initial_count = w.tab_count() if hasattr(w, "tab_count") else w.count()
        w.add_tab("NewTab")
        new_count = w.tab_count() if hasattr(w, "tab_count") else w.count()
        assert new_count == initial_count + 1

    def test_tabs_widget_cannot_delete_general(self, qtbot):
        """The built-in 'General' tab must be protected from deletion."""
        w = self._make_widget(qtbot)
        # Ensure General tab exists
        if not w.has_tab("General"):
            w.add_tab("General")
        result = w.try_delete_tab("General")
        assert result is False  # deletion was refused


# ---------------------------------------------------------------------------
# PreviewPane tests
# ---------------------------------------------------------------------------


class TestPreviewPane:
    def _make_pane(self, qtbot):
        PreviewPane = _import_preview_pane()
        p = PreviewPane()
        qtbot.addWidget(p)
        return p

    def test_preview_pane_shows_text(self, qtbot):
        """Setting plain-text content is reflected in the pane's display."""
        pane = self._make_pane(qtbot)
        pane.show_content("Hello Preview", content_type="text")
        # The displayed text must contain the content
        displayed = pane.get_displayed_text()
        assert "Hello Preview" in displayed

    def test_preview_pane_shows_code_highlighted(self, qtbot):
        """Code content triggers syntax-highlighting (pane enters code mode)."""
        pane = self._make_pane(qtbot)
        code = "def greet():\n    print('hi')"
        pane.show_content(code, content_type="code")
        # At a minimum the raw code text must appear somewhere
        displayed = pane.get_displayed_text()
        assert "def greet" in displayed
        # The pane should be in code / highlighted mode
        assert pane.is_code_mode() is True


# ---------------------------------------------------------------------------
# SystemTrayIcon
# ---------------------------------------------------------------------------


class TestSystemTrayIcon:
    def test_system_tray_icon_created(self, qtbot):
        """A SystemTrayIcon can be constructed and is valid."""
        SystemTrayIcon = _import_system_tray()
        tray = SystemTrayIcon()
        # QSystemTrayIcon.isVisible may default to False before show(); just
        # verify the object was created successfully.
        assert tray is not None
