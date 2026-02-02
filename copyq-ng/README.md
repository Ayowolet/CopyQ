# CopyQ-NG

![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3572A5?logo=python&logoColor=white)
![PyQt6](https://img.shields.io/badge/UI-PyQt6-44cc11?logo=Qt)
![License MIT](https://img.shields.io/badge/License-MIT-yellow?logo=opensource-initiative)
![Status: Sprint 1](https://img.shields.io/badge/Status-Sprint%201-blue)

## Overview

CopyQ-NG is the next-generation rewrite of the [CopyQ](https://hluk.github.io/CopyQ/)
clipboard manager.  It preserves CopyQ's philosophy of giving developers and
power users full programmatic access to their clipboard history while adding a
modern Python stack, an AI-powered intelligence layer, and a comprehensive
security model.  Everything runs locally by default; cloud and network features
are opt-in and are planned for Sprint 2.

---

## Features

### Core
- **Clipboard monitoring** — real-time capture with <5 ms latency via
  `pynput` + Qt event loop integration
- **SQLite storage** — powered by SQLAlchemy + `aiosqlite`; comfortably
  handles **100 000+ items** on a single machine
- **Tab management** — organise clipboard history into named, persistent tabs
- **Drag-and-drop** — reorder items and move them between tabs

### Intelligence
- **Auto-classification** — content is automatically tagged as text, code,
  URL, path, JSON, XML, image, PDF, etc. the moment it is captured
- **AI summarise / translate** — one-click summarisation and translation
  backed by **Ollama** (local), **OpenAI**, or **Anthropic**
- **Smart collections** — rule-based virtual tabs that populate themselves
  (e.g. "all Python snippets", "URLs from today")
- **Duplicate detection** — exact and near-duplicate items are flagged or
  merged automatically using `rapidfuzz`
- **OCR** — extract text from image clipboard entries (requires system
  `pytesseract`)

### Search
- **Whoosh full-text index** — every item is indexed on insert; sub-second
  queries on 100 K+ items
- **Boolean operators** — `AND`, `OR`, `NOT`, phrase queries, field filters
- **Fuzzy search** — typo-tolerant matching via `rapidfuzz`
- **Saved searches** — bookmark any query for one-click recall
- **Semantic search** *(optional)* — embedding-based similarity search;
  in-memory for Sprint 1, persistent vector store planned for Sprint 2

### Developer Tools
- **Pygments syntax highlighting** — 500+ language grammars; live preview in
  the detail pane
- **JSON / XML / YAML tree viewer** — collapsible, navigable tree for
  structured data
- **Regex tester** — paste a pattern and a candidate string; see match groups
  in real time
- **Diff viewer** — side-by-side or unified diff between any two clipboard
  entries
- **Git integration** — automatically tag items captured inside a git working
  tree with branch and commit metadata

### Security
- **Encrypted vault** — sensitive items are encrypted at rest with
  AES-256-GCM via the `cryptography` library
- **HMAC-chained audit log** — every vault read/write is recorded; the chain
  cannot be silently truncated
- **URL sanitisation** — clipboard URLs are scrubbed of tracking parameters
  before storage
- **Auto-clear sensitive content** — passwords and tokens are removed from
  history after a configurable TTL
- **Keyring-based API key storage** — AI backend secrets live in the OS
  keyring; never on disk in plain text

### UI
- **Dark / light / auto themes** — follows the OS appearance setting;
  additional themes via `.qss` stylesheets
- **List and grid views** — switch between a compact list and a tile grid
- **Rich preview** — rendered Markdown, syntax-highlighted code, inline image
  display, and PDF page previews (via PyMuPDF)
- **System tray icon** — runs unobtrusively in the background; accessible
  with a configurable global hotkey
- **Drag-and-drop** — reorder or move items between tabs without lifting a
  finger off the keyboard (optional)

### CLI
- **Full Typer CLI** — every feature in the GUI is reachable from the
  terminal (`copyq-ng --help`)
- **Monitor mode** — `copyq-ng monitor` starts the clipboard listener as a
  foreground or background process
- **Import / export** — move clipboard history in and out of CopyQ-NG in
  JSON or encrypted archive formats
- **Tab management** — create, rename, delete, and list tabs from the shell
- **Vault commands** — set up encryption, add/remove secrets, and view the
  audit log — all without a GUI

### Privacy
- **Local-only AI mode** — when backed by Ollama, no clipboard content ever
  leaves the machine
- **Biometric unlock support** — macOS Touch ID and Windows Hello integration
  via the system keyring
- **No plaintext secrets** — API keys, vault passwords, and tokens are
  stored exclusively in the OS keyring

---

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                      CLI  (Typer)                        │
│              copyq-ng monitor | vault | …                │
└────────────────────────┬────────────────────────────────┘
                         │
┌────────────────────────▼────────────────────────────────┐
│                  UI Layer  (PyQt6)                       │
│        MainWindow │ PreviewPanel │ SearchBar …          │
└────────────────────────┬────────────────────────────────┘
                         │  (both CLI and UI resolve deps
                         │   through the same container)
┌────────────────────────▼────────────────────────────────┐
│            DI Container  (dependency_injector)           │
│  ┌──────────┐ ┌────────────┐ ┌──────────┐ ┌──────────┐  │
│  │Intellig-│ │  Search    │ │ Security │ │   CLI    │  │
│  │  ence   │ │  Service   │ │ Service  │ │ Commands │  │
│  └────┬─────┘ └─────┬──────┘ └────┬─────┘ └──────────┘  │
│       │             │             │                      │
│  ┌────▼─────────────▼─────────────▼─────────────────┐   │
│  │            Repositories  (async)                  │   │
│  │  ClipboardRepo │ TabRepo │ TagRepo │ AuditRepo   │   │
│  └────────────────────┬──────────────────────────────┘   │
└───────────────────────┼─────────────────────────────────┘
                        │
          ┌─────────────▼─────────────┐
          │  SQLAlchemy + aiosqlite   │
          │         SQLite DB         │
          └───────────────────────────┘
```

The **Container** is the single source of truth for wiring.  Every service —
Intelligence (classifier, AI, dedup), Search (Whoosh index, filters),
Security (vault, encryption, audit log) — is registered as a provider.  Both
the PyQt6 UI layer and the Typer CLI resolve their dependencies through the
same container, guaranteeing identical behaviour regardless of entry point.

---

## Quick Start

### Prerequisites

| Requirement | Notes |
|---|---|
| Python 3.11+ | 3.12 recommended |
| Poetry | `pip install poetry` if not already available |
| *(optional)* Ollama | For local AI features without an API key |
| *(optional)* pytesseract | System-level install required for OCR |

### Installation

```bash
git clone https://github.com/Ayowolet/CopyQ.git
cd copyq-ng
poetry install
```

### Run

```bash
poetry run python -m copyqng      # Launch the GUI
poetry run copyq-ng --help         # Explore the full CLI
poetry run copyq-ng monitor        # Start clipboard monitoring (foreground)
```

### Configuration

Settings are resolved in this order (later values win):

1. Built-in defaults — `config/default.yaml`
2. Environment variables — see `.env.example` for the full list
3. CLI flags

#### AI back-end

Set the environment variable or YAML key:

```bash
export AI__BACKEND=ollama          # ollama | openai | anthropic
```

Store API keys securely (they go into the OS keyring, never a file):

```bash
poetry run copyq-ng vault setup
```

---

## Development

```bash
poetry install --with dev          # install dev dependencies
poetry run pytest                  # run the full test suite
poetry run ruff check src/         # lint
poetry run mypy src/               # type-check
poetry run black --check src/      # formatting check
```

### Pre-commit hooks

Install once per clone:

```bash
pre-commit install
```

Every commit will then automatically run `black`, `ruff`, and `mypy` before
it is recorded.

---

## Database & Migrations

CopyQ-NG uses **Alembic** for schema migrations on top of SQLAlchemy.

```bash
# Apply all pending migrations
poetry run alembic upgrade head

# Scaffold a new migration from model changes
poetry run alembic revision --autogenerate -m "description"
```

Migration scripts live in `alembic/versions/`.  The async `env.py` is
pre-configured to work with `aiosqlite`.

---

## Project Structure

```
src/copyqng/
├── __main__.py              # GUI entry-point
├── app/
│   ├── settings.py          # Pydantic settings model (loads YAML + env)
│   └── container.py         # dependency_injector Container definition
├── models/
│   ├── clipboard_item.py    # SQLAlchemy ORM – clipboard entries
│   ├── tab.py               # ORM – tabs
│   ├── tag.py               # ORM – tags
│   └── metadata.py          # ORM – per-item metadata (git, file path …)
├── database/
│   ├── engine.py            # Async engine + session factory
│   └── repositories/
│       ├── base.py          # Generic BaseRepository[T]
│       ├── clipboard_repo.py
│       ├── tab_repo.py
│       ├── tag_repo.py
│       └── audit_repo.py
├── intelligence/
│   ├── classifier.py        # Content-type auto-classification
│   ├── ai_service.py        # Ollama / OpenAI / Anthropic wrapper
│   ├── deduplication.py     # Exact + fuzzy duplicate detection
│   └── smart_collections.py # Rule-based virtual tabs
├── search/
│   ├── index.py             # Whoosh index management
│   └── filters.py           # Boolean, fuzzy, semantic filters
├── security/
│   ├── vault.py             # Encrypted-vault CRUD
│   ├── encryption.py        # AES-256-GCM helpers
│   ├── audit_log.py         # HMAC-chained append-only log
│   ├── sanitizer.py         # URL & token scrubbing
│   └── auto_clear.py        # TTL-based sensitive-content removal
├── ui/
│   ├── main_window.py       # Root QMainWindow
│   ├── preview_panel.py     # Rich-content preview widget
│   ├── search_bar.py        # Search input + live results
│   └── …                    # Additional Qt widgets
├── cli/
│   ├── main.py              # Typer app root & shared options
│   ├── clipboard_monitor.py # `monitor` sub-command
│   ├── vault_commands.py    # `vault` sub-commands
│   └── …                    # Tab, import/export sub-commands
├── automation/
│   └── …                    # Rule engine for smart collections
└── utils/
    └── …                    # Cross-cutting helpers (logging, paths …)
```

---

## License

This project is licensed under the **MIT License** — see [LICENSE](LICENSE)
for the full text.

---

## Contributing

Contributions are welcome.  Please read
[CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request.
