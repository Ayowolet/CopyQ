"""System tray icon and context menu for CopyQ-NG.

The tray icon provides quick access to the main window, a dynamic
"Recent Clips" submenu, a toggleable clipboard-monitor action, and
application quit.
"""

from __future__ import annotations

from PyQt6.QtWidgets import QSystemTrayIcon, QMenu, QAction, QApplication
from PyQt6.QtCore import pyqtSignal, Qt
from PyQt6.QtGui import QIcon, QPixmap, QPainter, QColor, QFont
import structlog

logger = structlog.get_logger(__name__)


def _build_tray_icon() -> QIcon:
    """Generate a simple programmatic icon for the system tray.

    Returns a 32x32 icon: a rounded rectangle with the letter 'C'.
    """
    size = 32
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setBrush(QColor("#89b4fa"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(1, 1, size - 2, size - 2, 6, 6)

    painter.setFont(QFont("Arial", 16, QFont.Weight.Bold))
    painter.setPen(QColor("#1e1e2e"))
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "C")
    painter.end()
    return QIcon(pixmap)


class SystemTrayIcon(QSystemTrayIcon):
    """Tray icon with show/hide, recent clips, monitor toggle, and quit.

    Signals
    -------
    show_window
        Emitted when the user requests the main window to appear.
    quit_app
        Emitted when the user selects "Quit".
    monitor_toggled(bool)
        Emitted with the new monitor state when the user toggles monitoring.
    """

    show_window = pyqtSignal()
    quit_app = pyqtSignal()
    monitor_toggled = pyqtSignal(bool)

    def __init__(self, parent: QApplication | None = None) -> None:
        super().__init__(parent)
        self._monitor_enabled: bool = True
        self._recent_clips_menu: QMenu | None = None
        self._monitor_action: QAction | None = None
        self.setIcon(_build_tray_icon())
        self.setToolTip("CopyQ-NG")
        self._setup_menu()
        logger.info("SystemTrayIcon created")

    # ------------------------------------------------------------------
    # internal setup
    # ------------------------------------------------------------------

    def _setup_menu(self) -> None:
        """Build and attach the context menu to the tray icon."""
        menu = QMenu()

        # --- Show / hide window -------------------------------------------
        show_action = QAction("Show CopyQ-NG", self)
        show_action.triggered.connect(self.show_window.emit)
        menu.addAction(show_action)

        menu.addSeparator()

        # --- Recent clips submenu -----------------------------------------
        self._recent_clips_menu = QMenu("Recent Clips", self)
        menu.addMenu(self._recent_clips_menu)

        menu.addSeparator()

        # --- Monitor clipboard --------------------------------------------
        self._monitor_action = QAction("Monitor Clipboard", self)
        self._monitor_action.setCheckable(True)
        self._monitor_action.setChecked(self._monitor_enabled)
        self._monitor_action.triggered.connect(self._on_monitor_toggled)
        menu.addAction(self._monitor_action)

        menu.addSeparator()

        # --- Quit ---------------------------------------------------------
        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(self.quit_app.emit)
        menu.addAction(quit_action)

        self.setContextMenu(menu)
        logger.debug("SystemTrayIcon menu built")

    # ------------------------------------------------------------------
    # slots
    # ------------------------------------------------------------------

    def _on_monitor_toggled(self, checked: bool) -> None:
        """Handle the monitor-clipboard action being toggled."""
        self._monitor_enabled = checked
        self.monitor_toggled.emit(checked)
        logger.debug("clipboard monitor toggled", enabled=checked)

    # ------------------------------------------------------------------
    # public API
    # ------------------------------------------------------------------

    def update_recent_clips(self, clips: list[str]) -> None:
        """Refresh the "Recent Clips" submenu with up to 5 items.

        Parameters
        ----------
        clips
            Plain-text previews of the most recent clipboard entries.
            Only the first 5 are shown; each is truncated to 60 chars.
        """
        if self._recent_clips_menu is None:
            return

        self._recent_clips_menu.clear()

        if not clips:
            placeholder = QAction("(empty)", self)
            placeholder.setEnabled(False)
            self._recent_clips_menu.addAction(placeholder)
            logger.debug("update_recent_clips: no clips")
            return

        for idx, clip in enumerate(clips[:5]):
            display = clip.replace("\n", " ")
            if len(display) > 60:
                display = display[:59] + "\u2026"
            action = QAction(f"{idx + 1}. {display}", self)
            # Capture the full clip text via a default argument closure
            action.triggered.connect(lambda checked, c=clip: self._copy_clip(c))
            self._recent_clips_menu.addAction(action)

        logger.debug("update_recent_clips", count=min(len(clips), 5))

    def show_notification(self, title: str, message: str) -> None:
        """Display a brief desktop notification from the tray icon.

        Parameters
        ----------
        title
            Notification title.
        message
            Body text of the notification.
        """
        self.showMessage(title, message)
        logger.debug("tray notification", title=title)

    # ------------------------------------------------------------------
    # private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _copy_clip(text: str) -> None:
        """Copy *text* to the system clipboard via Qt."""
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(text)
            logger.debug("tray quick-paste", length=len(text))
