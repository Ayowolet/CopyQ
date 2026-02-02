"""Application settings dialog with tabbed sections.

Tabs
----
General
    App name, data directory, theme, language.
Database
    SQLAlchemy URL, connection-pool size, echo toggle.
AI
    Backend selection (disabled / Ollama / OpenAI / Anthropic), model name,
    base URL, local-only mode, API-key persistence via the system keyring.
Search
    Search-index directory, semantic-search toggle, semantic-model name.
Security
    Encryption toggle, vault toggle, auto-clear toggle.
Clipboard
    Clipboard monitoring toggle, polling interval, maximum stored size.
"""

from __future__ import annotations

from typing import Any

from PyQt6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QTabWidget,
    QWidget,
    QFormLayout,
    QLineEdit,
    QComboBox,
    QCheckBox,
    QSpinBox,
    QDialogButtonBox,
    QLabel,
    QGroupBox,
    QPushButton,
    QFileDialog,
    QHBoxLayout,
    QMessageBox,
)
from PyQt6.QtCore import pyqtSignal
import structlog

from copyqng.app.settings import AppSettings

logger = structlog.get_logger(__name__)

# AI backend choices
_AI_BACKENDS = ["disabled", "ollama", "openai", "anthropic"]

# Theme choices
_THEMES = ["auto", "dark", "light"]

# Language choices (minimal seed)
_LANGUAGES = ["en", "es", "fr", "de", "ja", "zh", "ko"]


class SettingsDialog(QDialog):
    """Tabbed settings dialog.

    Signals
    -------
    settings_changed(object)
        Emitted with an updated :class:`AppSettings` instance when the
        user clicks OK or Apply.
    """

    settings_changed = pyqtSignal(object)

    def __init__(self, settings: AppSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._settings = settings
        self.setWindowTitle("Settings")
        self.setMinimumSize(600, 500)

        # Will be populated by _setup_ui
        # General
        self._app_name_edit: QLineEdit | None = None
        self._data_dir_edit: QLineEdit | None = None
        self._theme_combo: QComboBox | None = None
        self._language_combo: QComboBox | None = None

        # Database
        self._db_url_edit: QLineEdit | None = None
        self._pool_size_spin: QSpinBox | None = None
        self._db_echo_check: QCheckBox | None = None

        # AI
        self._ai_backend_combo: QComboBox | None = None
        self._ai_model_edit: QLineEdit | None = None
        self._ai_base_url_edit: QLineEdit | None = None
        self._ai_local_only_check: QCheckBox | None = None

        # Search
        self._search_index_dir_edit: QLineEdit | None = None
        self._semantic_check: QCheckBox | None = None
        self._semantic_model_edit: QLineEdit | None = None

        # Security
        self._encryption_check: QCheckBox | None = None
        self._vault_check: QCheckBox | None = None
        self._auto_clear_check: QCheckBox | None = None

        # Clipboard
        self._monitor_check: QCheckBox | None = None
        self._monitor_interval_spin: QSpinBox | None = None
        self._max_size_spin: QSpinBox | None = None

        self._setup_ui()
        self._populate_from_settings()
        logger.info("SettingsDialog opened")

    # ------------------------------------------------------------------
    # layout
    # ------------------------------------------------------------------

    def _setup_ui(self) -> None:
        """Build the full tabbed dialog."""
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)

        tabs = QTabWidget(self)

        tabs.addTab(self._build_general_tab(), "General")
        tabs.addTab(self._build_database_tab(), "Database")
        tabs.addTab(self._build_ai_tab(), "AI")
        tabs.addTab(self._build_search_tab(), "Search")
        tabs.addTab(self._build_security_tab(), "Security")
        tabs.addTab(self._build_clipboard_tab(), "Clipboard")

        root.addWidget(tabs)

        # --- OK / Cancel / Apply ----------------------------------------
        btn_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.Apply,
            self,
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        btn_box.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(
            self._apply_settings
        )
        root.addWidget(btn_box)

    # ---- tab builders ------------------------------------------------

    def _build_general_tab(self) -> QWidget:
        """General settings tab."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        form = QFormLayout()

        self._app_name_edit = QLineEdit()
        form.addRow("Application Name:", self._app_name_edit)

        # Data directory with browse button
        dir_row = QHBoxLayout()
        self._data_dir_edit = QLineEdit()
        self._data_dir_edit.setReadOnly(True)
        dir_row.addWidget(self._data_dir_edit)
        btn_browse = QPushButton("Browse…")
        btn_browse.clicked.connect(self._browse_data_dir)
        dir_row.addWidget(btn_browse)
        form.addRow("Data Directory:", dir_row)

        self._theme_combo = QComboBox()
        self._theme_combo.addItems(_THEMES)
        form.addRow("Theme:", self._theme_combo)

        self._language_combo = QComboBox()
        self._language_combo.addItems(_LANGUAGES)
        form.addRow("Language:", self._language_combo)

        layout.addLayout(form)
        layout.addStretch()
        return tab

    def _build_database_tab(self) -> QWidget:
        """Database settings tab."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        form = QFormLayout()

        self._db_url_edit = QLineEdit()
        self._db_url_edit.setPlaceholderText("sqlite:///data/copyqng.db")
        form.addRow("Database URL:", self._db_url_edit)

        self._pool_size_spin = QSpinBox()
        self._pool_size_spin.setRange(1, 50)
        self._pool_size_spin.setValue(5)
        form.addRow("Pool Size:", self._pool_size_spin)

        self._db_echo_check = QCheckBox("Echo SQL statements to log")
        form.addRow("", self._db_echo_check)

        layout.addLayout(form)
        layout.addStretch()
        return tab

    def _build_ai_tab(self) -> QWidget:
        """AI backend settings tab."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)

        group = QGroupBox("AI Backend")
        form = QFormLayout()

        self._ai_backend_combo = QComboBox()
        self._ai_backend_combo.addItems(_AI_BACKENDS)
        self._ai_backend_combo.currentTextChanged.connect(self._on_ai_backend_changed)
        form.addRow("Backend:", self._ai_backend_combo)

        self._ai_model_edit = QLineEdit()
        self._ai_model_edit.setPlaceholderText("e.g. llama3.1")
        form.addRow("Model Name:", self._ai_model_edit)

        self._ai_base_url_edit = QLineEdit()
        self._ai_base_url_edit.setPlaceholderText("http://localhost:11434")
        form.addRow("Base URL:", self._ai_base_url_edit)

        self._ai_local_only_check = QCheckBox("Local only (do not send data to remote APIs)")
        form.addRow("", self._ai_local_only_check)

        # Save API key button
        btn_save_key = QPushButton("Save API Key…")
        btn_save_key.clicked.connect(self._save_api_key)
        form.addRow("", btn_save_key)

        group.setLayout(form)
        layout.addWidget(group)
        layout.addStretch()
        return tab

    def _build_search_tab(self) -> QWidget:
        """Search settings tab."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        form = QFormLayout()

        # Index directory with browse
        idx_row = QHBoxLayout()
        self._search_index_dir_edit = QLineEdit()
        self._search_index_dir_edit.setReadOnly(True)
        idx_row.addWidget(self._search_index_dir_edit)
        btn_idx = QPushButton("Browse…")
        btn_idx.clicked.connect(self._browse_index_dir)
        idx_row.addWidget(btn_idx)
        form.addRow("Index Directory:", idx_row)

        self._semantic_check = QCheckBox("Enable semantic (vector) search")
        form.addRow("", self._semantic_check)

        self._semantic_model_edit = QLineEdit()
        self._semantic_model_edit.setPlaceholderText("all-MiniLM-L6-v2")
        form.addRow("Semantic Model:", self._semantic_model_edit)

        layout.addLayout(form)
        layout.addStretch()
        return tab

    def _build_security_tab(self) -> QWidget:
        """Security settings tab."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        form = QFormLayout()

        self._encryption_check = QCheckBox("Enable encryption at rest")
        form.addRow("", self._encryption_check)

        self._vault_check = QCheckBox("Enable secure vault for secrets")
        form.addRow("", self._vault_check)

        self._auto_clear_check = QCheckBox("Auto-clear clipboard on app exit")
        form.addRow("", self._auto_clear_check)

        layout.addLayout(form)
        layout.addStretch()
        return tab

    def _build_clipboard_tab(self) -> QWidget:
        """Clipboard monitoring settings tab."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        form = QFormLayout()

        self._monitor_check = QCheckBox("Monitor system clipboard")
        self._monitor_check.setChecked(True)
        form.addRow("", self._monitor_check)

        self._monitor_interval_spin = QSpinBox()
        self._monitor_interval_spin.setRange(100, 10000)
        self._monitor_interval_spin.setSuffix(" ms")
        self._monitor_interval_spin.setValue(500)
        form.addRow("Poll Interval:", self._monitor_interval_spin)

        self._max_size_spin = QSpinBox()
        self._max_size_spin.setRange(10, 100000)
        self._max_size_spin.setSuffix(" items")
        self._max_size_spin.setValue(10000)
        form.addRow("Max Stored Items:", self._max_size_spin)

        layout.addLayout(form)
        layout.addStretch()
        return tab

    # ------------------------------------------------------------------
    # populate from AppSettings
    # ------------------------------------------------------------------

    def _populate_from_settings(self) -> None:
        """Fill every widget from the current AppSettings instance.

        Uses ``getattr`` with safe defaults so that missing keys do not
        crash the dialog.
        """
        s = self._settings

        # General
        if self._app_name_edit:
            self._app_name_edit.setText(getattr(s, "app_name", "CopyQ-NG"))
        if self._data_dir_edit:
            self._data_dir_edit.setText(getattr(s, "data_dir", ""))
        if self._theme_combo:
            theme = getattr(s, "theme", "auto")
            idx = self._theme_combo.findText(theme)
            if idx >= 0:
                self._theme_combo.setCurrentIndex(idx)
        if self._language_combo:
            lang = getattr(s, "language", "en")
            idx = self._language_combo.findText(lang)
            if idx >= 0:
                self._language_combo.setCurrentIndex(idx)

        # Database
        if self._db_url_edit:
            self._db_url_edit.setText(getattr(s, "db_url", "sqlite:///data/copyqng.db"))
        if self._pool_size_spin:
            self._pool_size_spin.setValue(getattr(s, "db_pool_size", 5))
        if self._db_echo_check:
            self._db_echo_check.setChecked(getattr(s, "db_echo", False))

        # AI
        if self._ai_backend_combo:
            backend = getattr(s, "ai_backend", "disabled")
            idx = self._ai_backend_combo.findText(backend)
            if idx >= 0:
                self._ai_backend_combo.setCurrentIndex(idx)
        if self._ai_model_edit:
            self._ai_model_edit.setText(getattr(s, "ai_model_name", ""))
        if self._ai_base_url_edit:
            self._ai_base_url_edit.setText(getattr(s, "ai_base_url", ""))
        if self._ai_local_only_check:
            self._ai_local_only_check.setChecked(getattr(s, "ai_local_only", False))

        # Search
        if self._search_index_dir_edit:
            self._search_index_dir_edit.setText(getattr(s, "search_index_dir", ""))
        if self._semantic_check:
            self._semantic_check.setChecked(getattr(s, "semantic_search_enabled", False))
        if self._semantic_model_edit:
            self._semantic_model_edit.setText(getattr(s, "semantic_model_name", ""))

        # Security
        if self._encryption_check:
            self._encryption_check.setChecked(getattr(s, "encryption_enabled", False))
        if self._vault_check:
            self._vault_check.setChecked(getattr(s, "vault_enabled", False))
        if self._auto_clear_check:
            self._auto_clear_check.setChecked(getattr(s, "auto_clear", False))

        # Clipboard
        if self._monitor_check:
            self._monitor_check.setChecked(getattr(s, "clipboard_monitor", True))
        if self._monitor_interval_spin:
            self._monitor_interval_spin.setValue(getattr(s, "clipboard_interval_ms", 500))
        if self._max_size_spin:
            self._max_size_spin.setValue(getattr(s, "max_stored_items", 10000))

    # ------------------------------------------------------------------
    # collect current widget values into AppSettings
    # ------------------------------------------------------------------

    def _collect_settings(self) -> AppSettings:
        """Read every widget and return an updated AppSettings."""
        s = self._settings

        # General
        if self._app_name_edit:
            s.app_name = self._app_name_edit.text()
        if self._data_dir_edit:
            s.data_dir = self._data_dir_edit.text()
        if self._theme_combo:
            s.theme = self._theme_combo.currentText()
        if self._language_combo:
            s.language = self._language_combo.currentText()

        # Database
        if self._db_url_edit:
            s.db_url = self._db_url_edit.text()
        if self._pool_size_spin:
            s.db_pool_size = self._pool_size_spin.value()
        if self._db_echo_check:
            s.db_echo = self._db_echo_check.isChecked()

        # AI
        if self._ai_backend_combo:
            s.ai_backend = self._ai_backend_combo.currentText()
        if self._ai_model_edit:
            s.ai_model_name = self._ai_model_edit.text()
        if self._ai_base_url_edit:
            s.ai_base_url = self._ai_base_url_edit.text()
        if self._ai_local_only_check:
            s.ai_local_only = self._ai_local_only_check.isChecked()

        # Search
        if self._search_index_dir_edit:
            s.search_index_dir = self._search_index_dir_edit.text()
        if self._semantic_check:
            s.semantic_search_enabled = self._semantic_check.isChecked()
        if self._semantic_model_edit:
            s.semantic_model_name = self._semantic_model_edit.text()

        # Security
        if self._encryption_check:
            s.encryption_enabled = self._encryption_check.isChecked()
        if self._vault_check:
            s.vault_enabled = self._vault_check.isChecked()
        if self._auto_clear_check:
            s.auto_clear = self._auto_clear_check.isChecked()

        # Clipboard
        if self._monitor_check:
            s.clipboard_monitor = self._monitor_check.isChecked()
        if self._monitor_interval_spin:
            s.clipboard_interval_ms = self._monitor_interval_spin.value()
        if self._max_size_spin:
            s.max_stored_items = self._max_size_spin.value()

        return s

    # ------------------------------------------------------------------
    # dialog overrides
    # ------------------------------------------------------------------

    def accept(self) -> None:
        """Validate, emit ``settings_changed``, and close."""
        updated = self._collect_settings()
        self.settings_changed.emit(updated)
        logger.info("SettingsDialog: settings accepted")
        super().accept()

    def _apply_settings(self) -> None:
        """Emit ``settings_changed`` without closing the dialog."""
        updated = self._collect_settings()
        self.settings_changed.emit(updated)
        logger.info("SettingsDialog: settings applied (dialog remains open)")

    # ------------------------------------------------------------------
    # file-browser helpers
    # ------------------------------------------------------------------

    def _browse_data_dir(self) -> None:
        """Open a directory picker for the data directory."""
        path = QFileDialog.getExistingDirectory(self, "Select Data Directory")
        if path and self._data_dir_edit:
            self._data_dir_edit.setText(path)

    def _browse_index_dir(self) -> None:
        """Open a directory picker for the search-index directory."""
        path = QFileDialog.getExistingDirectory(self, "Select Index Directory")
        if path and self._search_index_dir_edit:
            self._search_index_dir_edit.setText(path)

    # ------------------------------------------------------------------
    # AI backend toggle
    # ------------------------------------------------------------------

    def _on_ai_backend_changed(self, text: str) -> None:
        """Enable/disable AI fields based on the selected backend."""
        enabled = text != "disabled"
        if self._ai_model_edit:
            self._ai_model_edit.setEnabled(enabled)
        if self._ai_base_url_edit:
            self._ai_base_url_edit.setEnabled(enabled and text == "ollama")
        if self._ai_local_only_check:
            self._ai_local_only_check.setEnabled(enabled)
        logger.debug("SettingsDialog: AI backend changed", backend=text)

    # ------------------------------------------------------------------
    # API key persistence
    # ------------------------------------------------------------------

    def _save_api_key(self) -> None:
        """Prompt for an API key and persist it via the system keyring.

        Falls back to a warning if the ``keyring`` package is unavailable.
        """
        backend = self._ai_backend_combo.currentText() if self._ai_backend_combo else "disabled"
        if backend == "disabled":
            QMessageBox.information(self, "No Backend", "Select an AI backend first.")
            return

        from PyQt6.QtWidgets import QInputDialog

        key, ok = QInputDialog.getText(
            self,
            "API Key",
            f"Enter your {backend} API key:",
            echo_mode=QLineEdit.EchoMode.Password,
        )
        if not ok or not key.strip():
            return

        try:
            import keyring

            service_name = f"copyqng-ai-{backend}"
            keyring.set_password(service_name, "api_key", key.strip())
            QMessageBox.information(self, "Saved", f"API key saved for {backend}.")
            logger.info("SettingsDialog: API key saved", backend=backend)
        except ImportError:
            QMessageBox.warning(
                self,
                "Keyring Unavailable",
                "The 'keyring' package is not installed.\n"
                "Install it with:  pip install keyring",
            )
            logger.warning("SettingsDialog: keyring not available")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Error", f"Failed to save API key: {exc}")
            logger.error("SettingsDialog: keyring error", error=str(exc))
