"""Application-wide settings, loaded from YAML, environment, and defaults.

The hierarchy is resolved in this order (later sources win):

1. Hard-coded defaults on the Pydantic models.
2. Values read from the YAML file passed to :meth:`AppSettings.from_yaml`.
3. Environment variables (using ``__`` as the nesting delimiter).

All sub-settings are plain :class:`~pydantic.BaseModel` instances so they
can be composed and validated independently.  The top-level
:class:`AppSettings` is a :class:`~pydantic_settings.BaseSettings` so that
it automatically picks up environment overrides.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


# ---------------------------------------------------------------------------
# Sub-setting blocks
# ---------------------------------------------------------------------------


class LoggingSettings(BaseModel):
    """Controls log verbosity and serialisation format."""

    level: str = "INFO"
    format: str = "json"  # json | console


class DatabaseSettings(BaseModel):
    """SQLAlchemy async-engine configuration."""

    url: str = "sqlite+aiosqlite:///~/.copyqng/copyqng.db"
    pool_size: int = 5
    echo: bool = False
    pool_pre_ping: bool = True


class AISettings(BaseModel):
    """Configuration for the pluggable AI/LLM back-end."""

    backend: str = "disabled"  # ollama | openai | anthropic | disabled
    model_name: str = "gpt-4o-mini"
    base_url: str | None = None
    api_key: str | None = None
    local_only: bool = False
    max_retries: int = 3


class SearchSettings(BaseModel):
    """Full-text and optional semantic search settings."""

    index_dir: str = "~/.copyqng/search_index"
    semantic_enabled: bool = False
    model_name: str = "all-MiniLM-L6-v2"


class SecuritySettings(BaseModel):
    """Encryption, vault, and auto-clear policy."""

    encryption_enabled: bool = True
    vault_enabled: bool = False
    auto_clear_enabled: bool = True
    auto_clear_patterns: list[str] = Field(
        default_factory=lambda: [
            r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b",  # credit cards
            r"-----BEGIN.*PRIVATE KEY-----",  # private keys
        ]
    )


class UISettings(BaseModel):
    """User-interface presentation preferences."""

    theme: str = "auto"  # dark | light | auto
    language: str = "en"
    default_view: str = "list"  # list | grid


class ClipboardSettings(BaseModel):
    """Clipboard monitoring policy."""

    monitoring_enabled: bool = True
    monitor_interval_ms: int = 50
    max_item_size_kb: int = 10240


# ---------------------------------------------------------------------------
# Top-level settings
# ---------------------------------------------------------------------------

# Mapping from YAML top-level keys to AppSettings field names.
# The YAML file uses short keys; ``app`` is unpacked into the flat top-level
# fields (``app_name``, ``version``, ``data_dir``).
_YAML_APP_FIELDS: dict[str, str] = {
    "name": "app_name",
    "version": "version",
    "data_dir": "data_dir",
}

# Sub-model field names that map 1-to-1 from YAML keys.
_YAML_SUB_FIELDS: list[str] = [
    "logging",
    "database",
    "ai",
    "search",
    "security",
    "ui",
    "clipboard",
]


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge *override* into *base*, returning a new dict.

    Scalar values in *override* replace those in *base*.  Dicts at the same
    key are merged recursively.  ``None`` values in *override* are kept as-is
    (they are a valid explicit choice, e.g. ``base_url: null``).
    """
    merged: dict[str, Any] = dict(base)
    for key, value in override.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


class AppSettings(BaseSettings):
    """Root settings object for the entire application.

    Instantiate directly for defaults-plus-env behaviour, or use the
    :meth:`from_yaml` class method to layer a YAML file underneath the
    environment overrides.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_nested_delimiter="__",
        extra="ignore",
    )

    app_name: str = "CopyQ-NG"
    version: str = "0.1.0"
    data_dir: str = "~/.copyqng"
    logging: LoggingSettings = LoggingSettings()
    database: DatabaseSettings = DatabaseSettings()
    ai: AISettings = AISettings()
    search: SearchSettings = SearchSettings()
    security: SecuritySettings = SecuritySettings()
    ui: UISettings = UISettings()
    clipboard: ClipboardSettings = ClipboardSettings()

    # ------------------------------------------------------------------
    # Factory helpers
    # ------------------------------------------------------------------

    @classmethod
    def from_yaml(cls, path: str | Path) -> AppSettings:
        """Load settings by merging a YAML file with hard-coded defaults.

        Resolution order (highest priority last):
            1. Hard-coded Pydantic defaults.
            2. Values from *path* (YAML).
            3. Environment variables (handled automatically by
               :class:`~pydantic_settings.BaseSettings`).

        Parameters
        ----------
        path:
            Path to the YAML configuration file.  Relative paths are
            resolved against the current working directory.

        Returns
        -------
        AppSettings
            A fully-validated settings instance.
        """
        yaml_path = Path(path).resolve()

        # If the file does not exist, fall back to pure defaults + env.
        if not yaml_path.is_file():
            return cls()

        with yaml_path.open("r", encoding="utf-8") as fh:
            raw: dict[str, Any] | None = yaml.safe_load(fh)

        if raw is None:
            # Empty YAML file -- treat as no overrides.
            return cls()

        # Translate the YAML structure into the flat dict that Pydantic
        # expects for model_validate.
        init_values: dict[str, Any] = {}

        # --- ``app`` block -> flat top-level fields ---
        app_block: dict[str, Any] = raw.get("app", {})
        for yaml_key, settings_key in _YAML_APP_FIELDS.items():
            if yaml_key in app_block:
                init_values[settings_key] = app_block[yaml_key]

        # --- sub-model blocks (key names match field names) ---
        for field_name in _YAML_SUB_FIELDS:
            if field_name in raw:
                init_values[field_name] = raw[field_name]

        # Build defaults from the model so that the deep merge has a
        # complete base to work from.
        defaults: dict[str, Any] = cls.model_construct().model_dump()

        # Deep-merge YAML values on top of defaults.
        merged = _deep_merge(defaults, init_values)

        # model_validate will run validation; BaseSettings.__init__ will
        # then layer environment variables on top automatically.
        return cls.model_validate(merged)

    # ------------------------------------------------------------------
    # Convenience accessors
    # ------------------------------------------------------------------

    def get_data_dir(self) -> Path:
        """Resolve ``data_dir``, create it if it does not exist, and return it.

        The tilde (``~``) is expanded to the user's home directory.
        """
        resolved = Path(self.data_dir).expanduser().resolve()
        resolved.mkdir(parents=True, exist_ok=True)
        return resolved

    def get_db_path(self) -> Path:
        """Return the absolute path to the SQLite database file."""
        return self.get_data_dir() / "copyqng.db"
