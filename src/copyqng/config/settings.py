"""Configuration management using pydantic-settings.

This module provides centralized configuration management with support for:
- Environment variables (.env files)
- YAML configuration files
- TOML configuration files
- Type validation and defaults
"""

import os
from pathlib import Path
from typing import Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings with validation and environment variable support.

    All settings can be overridden via environment variables with COPYQNG_ prefix.
    For example: COPYQNG_MAX_ITEMS=500
    """

    model_config = SettingsConfigDict(
        env_prefix="COPYQNG_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="allow",
    )

    # Application Settings
    app_name: str = Field(default="CopyQ-NG", description="Application name")
    app_version: str = Field(default="1.0.0", description="Application version")
    debug: bool = Field(default=False, description="Enable debug mode")

    # Clipboard Settings
    max_items: int = Field(
        default=200,
        ge=1,
        le=100000,
        description="Maximum number of items per tab",
    )
    clipboard_check_interval_ms: int = Field(
        default=100,
        ge=50,
        le=5000,
        description="Clipboard monitoring interval in milliseconds",
    )
    enable_clipboard_monitoring: bool = Field(
        default=True,
        description="Enable automatic clipboard monitoring",
    )
    clipboard_tab_name: str = Field(
        default="clipboard",
        description="Default clipboard tab name",
    )

    # Storage Settings
    database_path: Optional[Path] = Field(
        default=None,
        description="Database file path (defaults to user data directory)",
    )
    item_data_threshold: int = Field(
        default=1024,
        ge=0,
        description="Size threshold in bytes for external file storage",
    )
    external_data_path: Optional[Path] = Field(
        default=None,
        description="Path for external data files (defaults to user data directory)",
    )

    # Security Settings
    enable_encryption: bool = Field(
        default=False,
        description="Enable vault encryption for sensitive items",
    )
    encryption_algorithm: str = Field(
        default="AES-256-GCM",
        description="Encryption algorithm",
    )
    key_derivation_iterations: int = Field(
        default=100000,
        ge=10000,
        description="PBKDF2 iterations for key derivation",
    )
    auto_lock_timeout_minutes: int = Field(
        default=15,
        ge=0,
        description="Auto-lock vault after inactivity (0 = disabled)",
    )

    # Privacy Settings
    enable_url_sanitization: bool = Field(
        default=True,
        description="Strip tracking parameters from URLs",
    )
    blocked_apps: list[str] = Field(
        default_factory=list,
        description="List of applications to block from clipboard monitoring",
    )
    sensitive_patterns: list[str] = Field(
        default_factory=lambda: [
            r"\b[0-9]{13,19}\b",  # Credit cards
            r"-----BEGIN .* PRIVATE KEY-----",  # Private keys
        ],
        description="Regex patterns for sensitive content detection",
    )
    auto_clear_after_minutes: int = Field(
        default=0,
        ge=0,
        description="Auto-clear sensitive items after N minutes (0 = disabled)",
    )

    # UI Settings
    theme: str = Field(
        default="auto",
        description="UI theme: 'dark', 'light', or 'auto'",
    )
    window_width: int = Field(default=800, ge=400, description="Main window width")
    window_height: int = Field(default=600, ge=300, description="Main window height")
    show_system_tray: bool = Field(
        default=True,
        description="Show system tray icon",
    )
    show_preview_pane: bool = Field(
        default=True,
        description="Show preview pane by default",
    )
    preview_pane_position: str = Field(
        default="right",
        description="Preview pane position: 'right' or 'bottom'",
    )

    # Search Settings
    enable_fuzzy_search: bool = Field(
        default=True,
        description="Enable fuzzy search matching",
    )
    fuzzy_search_threshold: int = Field(
        default=80,
        ge=0,
        le=100,
        description="Fuzzy search similarity threshold (0-100)",
    )
    max_search_results: int = Field(
        default=1000,
        ge=10,
        description="Maximum number of search results",
    )

    # Logging Settings
    log_level: str = Field(
        default="INFO",
        description="Logging level: DEBUG, INFO, WARNING, ERROR, CRITICAL",
    )
    log_format: str = Field(
        default="console",
        description="Log format: 'console' or 'json'",
    )
    log_file_path: Optional[Path] = Field(
        default=None,
        description="Log file path (None = no file logging)",
    )
    log_rotation_size_mb: int = Field(
        default=10,
        ge=1,
        description="Log file rotation size in MB",
    )

    # Keyboard Shortcuts
    keyboard_shortcuts: dict[str, str] = Field(
        default_factory=lambda: {
            "show_window": "Cmd+Shift+V",
            "hide_window": "Escape",
            "paste_item_1": "Cmd+Shift+1",
            "paste_item_2": "Cmd+Shift+2",
            "paste_item_3": "Cmd+Shift+3",
            "paste_item_4": "Cmd+Shift+4",
            "paste_item_5": "Cmd+Shift+5",
            "search": "Cmd+F",
            "clear_filter": "Cmd+Shift+F",
        },
        description="Keyboard shortcut mappings",
    )

    # Developer Tools
    enable_syntax_highlighting: bool = Field(
        default=True,
        description="Enable syntax highlighting in preview",
    )
    enable_code_formatting: bool = Field(
        default=True,
        description="Enable code formatting tools",
    )
    code_preview_max_lines: int = Field(
        default=10000,
        ge=100,
        description="Maximum lines to display in code preview",
    )

    # Performance Settings
    lazy_load_items: bool = Field(
        default=True,
        description="Lazy load clipboard items for better performance",
    )
    items_per_page: int = Field(
        default=100,
        ge=10,
        le=1000,
        description="Number of items to load per page",
    )
    enable_database_wal: bool = Field(
        default=True,
        description="Enable SQLite WAL mode for better concurrency",
    )

    # Cloud Sync Settings
    enable_sync: bool = Field(
        default=False,
        description="Enable cloud synchronization",
    )
    sync_server_url: str = Field(
        default="https://sync.copyqng.com",
        description="Sync server URL",
    )
    sync_interval_seconds: int = Field(
        default=300,  # 5 minutes
        ge=60,
        description="Automatic sync interval in seconds",
    )
    sync_on_change: bool = Field(
        default=True,
        description="Sync immediately on local changes",
    )

    # Bandwidth Settings
    sync_upload_rate_kbps: int = Field(
        default=1024,  # 1 MB/s
        ge=64,
        description="Upload bandwidth limit in KB/s",
    )
    sync_download_rate_kbps: int = Field(
        default=2048,  # 2 MB/s
        ge=64,
        description="Download bandwidth limit in KB/s",
    )

    # Sync Behavior
    sync_max_retries: int = Field(
        default=5,
        ge=1,
        description="Maximum retry attempts for failed syncs",
    )
    sync_conflict_resolution: str = Field(
        default="manual",
        description="Conflict resolution strategy: manual, local_wins, server_wins",
    )
    sync_history_retention_days: int = Field(
        default=30,
        ge=1,
        description="Number of days to retain sync history",
    )

    # Selective Sync
    sync_tabs: list[str] = Field(
        default_factory=list,
        description="List of tab names to sync (empty = all tabs)",
    )
    sync_exclude_large_items: bool = Field(
        default=True,
        description="Exclude items larger than threshold from sync",
    )
    sync_max_item_size_mb: int = Field(
        default=10,
        ge=1,
        description="Maximum item size for sync in MB",
    )

    # Security
    sync_encryption_enabled: bool = Field(
        default=True,
        description="Enable end-to-end encryption (should always be True)",
    )
    sync_verify_checksums: bool = Field(
        default=True,
        description="Verify data integrity with checksums",
    )

    @field_validator("theme")
    @classmethod
    def validate_theme(cls, v: str) -> str:
        """Validate theme setting."""
        allowed = ["dark", "light", "auto"]
        if v.lower() not in allowed:
            raise ValueError(f"Theme must be one of {allowed}")
        return v.lower()

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        """Validate log level."""
        allowed = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        v_upper = v.upper()
        if v_upper not in allowed:
            raise ValueError(f"Log level must be one of {allowed}")
        return v_upper

    @field_validator("preview_pane_position")
    @classmethod
    def validate_preview_position(cls, v: str) -> str:
        """Validate preview pane position."""
        allowed = ["right", "bottom"]
        if v.lower() not in allowed:
            raise ValueError(f"Preview position must be one of {allowed}")
        return v.lower()

    @field_validator("sync_conflict_resolution")
    @classmethod
    def validate_sync_conflict_resolution(cls, v: str) -> str:
        """Validate sync conflict resolution strategy."""
        allowed = ["manual", "local_wins", "server_wins"]
        if v.lower() not in allowed:
            raise ValueError(f"Sync conflict resolution must be one of {allowed}")
        return v.lower()

    @field_validator("database_path", "external_data_path", "log_file_path")
    @classmethod
    def validate_path(cls, v: Optional[Path]) -> Optional[Path]:
        """Ensure paths are absolute and expanded."""
        if v is None:
            return None
        path = Path(v).expanduser().resolve()
        return path

    def get_user_data_dir(self) -> Path:
        """Get platform-specific user data directory.

        Returns:
            Path to user data directory
        """
        if os.name == "nt":  # Windows
            base = Path(os.getenv("APPDATA", Path.home() / "AppData" / "Roaming"))
        elif os.name == "posix":
            if os.uname().sysname == "Darwin":  # macOS
                base = Path.home() / "Library" / "Application Support"
            else:  # Linux
                base = Path(os.getenv("XDG_DATA_HOME", Path.home() / ".local" / "share"))
        else:
            base = Path.home()

        data_dir = base / "CopyQ-NG"
        data_dir.mkdir(parents=True, exist_ok=True)
        return data_dir

    def get_database_path(self) -> Path:
        """Get actual database path (with fallback to default).

        Returns:
            Path to database file
        """
        if self.database_path:
            return self.database_path
        return self.get_user_data_dir() / "copyqng.db"

    def get_external_data_path(self) -> Path:
        """Get external data storage path.

        Returns:
            Path to external data directory
        """
        if self.external_data_path:
            return self.external_data_path
        path = self.get_user_data_dir() / "data"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def get_config_dir(self) -> Path:
        """Get configuration directory.

        Returns:
            Path to config directory
        """
        if os.name == "nt":  # Windows
            base = Path(os.getenv("APPDATA", Path.home() / "AppData" / "Roaming"))
        elif os.name == "posix":
            if os.uname().sysname == "Darwin":  # macOS
                base = Path.home() / "Library" / "Preferences"
            else:  # Linux
                base = Path(os.getenv("XDG_CONFIG_HOME", Path.home() / ".config"))
        else:
            base = Path.home()

        config_dir = base / "CopyQ-NG"
        config_dir.mkdir(parents=True, exist_ok=True)
        return config_dir

    def save_to_file(self, file_path: Optional[Path] = None) -> None:
        """Save current settings to a YAML or TOML file.

        Args:
            file_path: Path to save file (default: config_dir/settings.yaml)
        """
        import yaml

        if file_path is None:
            file_path = self.get_config_dir() / "settings.yaml"

        data = self.model_dump(exclude_none=True)

        with open(file_path, "w") as f:
            yaml.dump(data, f, default_flow_style=False, sort_keys=False)

    @classmethod
    def load_from_file(cls, file_path: Path) -> "Settings":
        """Load settings from YAML or TOML file.

        Args:
            file_path: Path to settings file

        Returns:
            Settings instance

        Raises:
            FileNotFoundError: If file doesn't exist
        """
        if not file_path.exists():
            raise FileNotFoundError(f"Settings file not found: {file_path}")

        if file_path.suffix in [".yaml", ".yml"]:
            import yaml

            with open(file_path) as f:
                data = yaml.safe_load(f)
        elif file_path.suffix == ".toml":
            import toml

            with open(file_path) as f:
                data = toml.load(f)
        else:
            raise ValueError(f"Unsupported file format: {file_path.suffix}")

        return cls(**data)


# Global settings instance
_settings: Optional[Settings] = None


def get_settings() -> Settings:
    """Get global settings instance (singleton pattern).

    Returns:
        Settings instance
    """
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reload_settings() -> Settings:
    """Reload settings from environment/files.

    Returns:
        New settings instance
    """
    global _settings
    _settings = Settings()
    return _settings
