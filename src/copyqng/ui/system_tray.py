"""System tray icon for CopyQ-NG."""

from typing import Optional

from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

from copyqng.config.settings import get_settings
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class SystemTray(QSystemTrayIcon):
    """System tray icon with menu."""

    def __init__(self, parent=None) -> None:
        """Initialize system tray.

        Args:
            parent: Parent widget (main window)
        """
        super().__init__(parent)

        self.settings = get_settings()
        self.main_window = parent

        # Use a simple icon for now (would use actual icon in production)
        # self.setIcon(QIcon("path/to/icon.png"))

        self._create_menu()
        self.activated.connect(self._on_activated)

        logger.info("system_tray_initialized")

    def _create_menu(self) -> None:
        """Create tray menu."""
        menu = QMenu()

        # Show/Hide action
        show_action = QAction("Show/Hide", self)
        show_action.triggered.connect(self._toggle_window)
        menu.addAction(show_action)

        menu.addSeparator()

        # Recent items (placeholder for now)
        recent_menu = menu.addMenu("Recent Items")
        recent_menu.addAction("(No recent items)")

        menu.addSeparator()

        # Enable/Disable monitoring
        monitoring_action = QAction("Disable Monitoring", self)
        monitoring_action.setCheckable(True)
        monitoring_action.triggered.connect(self._toggle_monitoring)
        menu.addAction(monitoring_action)

        menu.addSeparator()

        # Exit
        exit_action = QAction("Exit", self)
        exit_action.triggered.connect(self._on_exit)
        menu.addAction(exit_action)

        self.setContextMenu(menu)

    def _on_activated(self, reason) -> None:
        """Handle tray icon activation.

        Args:
            reason: Activation reason
        """
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            # Left click - toggle window
            self._toggle_window()

    def _toggle_window(self) -> None:
        """Toggle main window visibility."""
        if self.main_window:
            if self.main_window.isVisible():
                self.main_window.hide()
            else:
                self.main_window.show()
                self.main_window.activateWindow()

    def _toggle_monitoring(self, checked: bool) -> None:
        """Toggle clipboard monitoring.

        Args:
            checked: Monitoring enabled state
        """
        logger.info("monitoring_toggle_requested", enabled=not checked)
        self.showMessage(
            "CopyQ-NG",
            "Monitoring toggle not yet implemented",
            QSystemTrayIcon.MessageIcon.Information,
            2000,
        )

    def _on_exit(self) -> None:
        """Exit application."""
        if self.main_window:
            self.main_window.close()
