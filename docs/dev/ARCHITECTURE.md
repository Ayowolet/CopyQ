# CopyQ-NG Architecture

System architecture and design decisions for CopyQ-NG.

## Overview

CopyQ-NG is a modern Python-based clipboard manager built with:
- **PyQt6** for GUI
- **SQLAlchemy** for database ORM
- **Click** for CLI
- **Structlog** for logging
- **Pydantic** for configuration

## Architecture Layers

```
┌─────────────────────────────────────────────────────────────┐
│                    User Interfaces                           │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐   │
│  │   GUI    │  │   CLI    │  │   REPL   │  │  Tray    │   │
│  │ (PyQt6)  │  │ (Click)  │  │   (cmd)  │  │ (PyQt6)  │   │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘   │
└─────────────────────────────────────────────────────────────┘
                            │
┌─────────────────────────────────────────────────────────────┐
│                    Business Logic                            │
│  ┌──────────────┐  ┌───────────────┐  ┌────────────────┐  │
│  │ Item Manager │  │  Tab Manager  │  │ Clipboard      │  │
│  │              │  │               │  │ Monitor        │  │
│  └──────────────┘  └───────────────┘  └────────────────┘  │
│                                                              │
│  ┌──────────────┐  ┌───────────────┐  ┌────────────────┐  │
│  │ Search       │  │  Automation   │  │ Security       │  │
│  │ Engine       │  │  (Triggers)   │  │ (Vault)        │  │
│  └──────────────┘  └───────────────┘  └────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                            │
┌─────────────────────────────────────────────────────────────┐
│                    Data Access Layer                         │
│  ┌──────────────┐  ┌───────────────┐  ┌────────────────┐  │
│  │    Tab       │  │     Item      │  │      Tag       │  │
│  │  Repository  │  │  Repository   │  │   Repository   │  │
│  └──────────────┘  └───────────────┘  └────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                            │
┌─────────────────────────────────────────────────────────────┐
│                    Storage Layer                             │
│  ┌──────────────┐  ┌───────────────┐  ┌────────────────┐  │
│  │   SQLite     │  │  External     │  │   Keyring      │  │
│  │   Database   │  │  File Store   │  │ (Credentials)  │  │
│  └──────────────┘  └───────────────┘  └────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

## Core Components

### 1. Configuration (`config/`)

**settings.py** - Centralized configuration using Pydantic.

- Platform-specific paths (macOS, Linux, Windows)
- Environment variable support (`COPYQNG_*`)
- Configuration file support (.env, YAML, TOML)
- Runtime validation with Pydantic

**Key Features**:
- Type-safe configuration
- Default values with validation
- Easy testing with overrides

### 2. Storage Layer (`storage/`)

**database.py** - SQLAlchemy engine and session management.

- SQLite backend (portable, serverless)
- WAL mode for better concurrency
- Connection pooling
- Session factory with context managers

**models.py** - ORM models for database tables.

Tables:
- `tabs` - Clipboard tabs
- `clipboard_items` - Main items table
- `item_data` - MIME-typed content
- `item_tags` - Many-to-many tag relationships
- `item_notes` - Notes attached to items

**repositories.py** - Repository pattern for data access.

- `TabRepository` - Tab CRUD operations
- `ItemRepository` - Item management with caching
- `TagRepository` - Tag operations
- `NoteRepository` - Note operations

**Design Decisions**:
- Repository pattern for clean separation
- External file storage for items >1KB
- SHA256 content hashing for deduplication
- Strategic indexes for query performance

### 3. Core Logic (`core/`)

**clipboard_monitor.py** - System clipboard monitoring.

- Cross-platform clipboard access
- macOS NSPasteboard integration
- Change detection via content hashing
- Async polling with configurable interval
- MIME type preservation

**item_manager.py** - Business logic for items.

- Add/delete/update items
- Deduplication via content hash
- Auto-tagging based on content type
- LRU tracking (accessed_at field)
- Max items enforcement

**tab_manager.py** - Tab management.

- Create/delete/rename tabs
- Active tab tracking
- Per-tab configuration
- Default tabs on first run

**search.py** - Advanced search engine.

- Multi-criteria filtering
- Regex search support
- Content type filtering
- Date range queries
- Performance-optimized queries

**Design Patterns**:
- Singleton managers (global instances)
- Repository pattern for persistence
- Event-driven architecture (triggers)

### 4. Security (`security/`)

**vault.py** - Encrypted storage for sensitive items.

- AES-256-GCM encryption
- PBKDF2 key derivation (100k iterations)
- Master password via system keychain
- Per-item encryption support

**sanitizer.py** - Privacy protection.

- URL tracking parameter removal (30+ parameters)
- Sensitive content detection
- Application blocking
- Active window detection

**auto_clear.py** - Automatic item deletion.

- Time-based rules
- Content-based rules (sensitive patterns)
- Application-based rules
- Background async task

**Security Principles**:
- Defense in depth
- Explicit opt-in for encryption
- Sensitive data never logged
- System keychain integration

### 5. Automation (`automation/`)

**triggers.py** - Event-based automation.

- Event types: clipboard_change, item_added, app_start, etc.
- Script loading from `~/.config/CopyQ-NG/scripts/`
- Python script integration
- Enable/disable individual triggers

**actions.py** - Predefined automation actions.

Actions:
- URL sanitization
- Code formatting (black, JSON, XML)
- Auto-tagging
- External app integration
- Shell command execution
- System notifications

**shortcuts.py** - Global keyboard shortcuts.

- pynput integration
- Platform-specific modifier keys
- Configurable hotkey registration
- Non-blocking execution

### 6. User Interfaces

**CLI (`cli/`)** - Command-line interface.

- Click-based commands
- Mirrors CopyQ command structure
- JSON output support
- Stdin/stdout piping
- Interactive REPL with history

**GUI (`ui/`)** - PyQt6 graphical interface.

Components:
- Main window with menu/toolbar
- Clipboard browser (list view)
- Preview pane (text/code/HTML)
- System tray integration
- Context menus

**Design Philosophy**:
- CLI-first design (all features accessible via CLI)
- GUI as convenience layer
- Keyboard-friendly
- Minimal clicks for common operations

### 7. Utilities (`utils/`)

**logger.py** - Structured logging with structlog.

- Context binding
- Performance timing decorators
- JSON and console output
- Log level filtering

**content_detection.py** - Content type detection.

- Regex-based detection (15+ types)
- Language detection for code
- Sensitive content detection
- JSON/XML validation

**dev_tools.py** - Developer utilities.

- Syntax highlighting (Pygments)
- Code formatting
- JSON/XML validation
- Diff generation

## Data Flow

### Adding a Clipboard Item

```
User copies text
       ↓
Clipboard Monitor detects change
       ↓
Item Manager checks for duplicates
       ↓
Content Detection analyzes text
       ↓
Auto-tagging applied
       ↓
Item Repository saves to database
       ↓
Triggers emit item_added event
       ↓
Automation actions execute
       ↓
GUI refreshes display
```

### Searching Items

```
User enters search query
       ↓
Search Engine receives filter criteria
       ↓
Item Manager searches database
       ↓
Repository executes optimized query
       ↓
Additional filters applied
       ↓
Results returned to UI
```

## Database Schema

```sql
-- Tabs
CREATE TABLE tabs (
    id INTEGER PRIMARY KEY,
    name TEXT UNIQUE NOT NULL,
    icon TEXT,
    max_items INTEGER,
    store_items BOOLEAN DEFAULT 1,
    created_at TIMESTAMP,
    updated_at TIMESTAMP
);

-- Clipboard Items
CREATE TABLE clipboard_items (
    id INTEGER PRIMARY KEY,
    tab_id INTEGER NOT NULL,
    content_hash TEXT NOT NULL,
    created_at TIMESTAMP,
    accessed_at TIMESTAMP,
    is_pinned BOOLEAN DEFAULT 0,
    is_favorite BOOLEAN DEFAULT 0,
    source_app TEXT,
    source_window_title TEXT,
    FOREIGN KEY (tab_id) REFERENCES tabs(id) ON DELETE CASCADE
);

CREATE INDEX idx_content_hash ON clipboard_items(content_hash);
CREATE INDEX idx_created_at ON clipboard_items(created_at);
CREATE INDEX idx_tab_created ON clipboard_items(tab_id, created_at);

-- Item Data (MIME-typed content)
CREATE TABLE item_data (
    id INTEGER PRIMARY KEY,
    item_id INTEGER NOT NULL,
    mime_type TEXT NOT NULL,
    data BLOB,
    is_external BOOLEAN DEFAULT 0,
    size_bytes INTEGER,
    FOREIGN KEY (item_id) REFERENCES clipboard_items(id) ON DELETE CASCADE
);

CREATE INDEX idx_item_mime ON item_data(item_id, mime_type);

-- Tags
CREATE TABLE item_tags (
    id INTEGER PRIMARY KEY,
    item_id INTEGER NOT NULL,
    tag TEXT NOT NULL,
    FOREIGN KEY (item_id) REFERENCES clipboard_items(id) ON DELETE CASCADE
);

CREATE INDEX idx_tag ON item_tags(tag);

-- Notes
CREATE TABLE item_notes (
    id INTEGER PRIMARY KEY,
    item_id INTEGER NOT NULL,
    note TEXT,
    created_at TIMESTAMP,
    FOREIGN KEY (item_id) REFERENCES clipboard_items(id) ON DELETE CASCADE
);
```

## Design Decisions

### Why SQLite?
- **Portable**: Single file, no server needed
- **Reliable**: ACID transactions
- **Fast**: Optimized for local access
- **Embeddable**: No external dependencies

### Why Repository Pattern?
- **Testability**: Easy to mock data access
- **Separation**: Business logic independent of storage
- **Flexibility**: Can swap backends without changing logic
- **Clean**: Single responsibility principle

### Why Singleton Managers?
- **Global State**: Single source of truth
- **Convenience**: Easy access throughout codebase
- **Lifecycle**: Centralized initialization/cleanup
- **Thread Safety**: Can add locking if needed

### External File Storage
- **Performance**: Avoid large BLOBs in database
- **Scalability**: Better for large items
- **Flexibility**: Can use different storage backends
- **Implementation**: Hash-based directory structure

### Content Hashing
- **Deduplication**: Avoid storing duplicates
- **Performance**: Fast lookup by hash
- **Consistency**: SHA256 provides unique IDs
- **Security**: One-way hash prevents reverse lookup

## Performance Considerations

### Database Optimization
- Strategic indexes on frequently queried columns
- WAL mode for better concurrency
- Connection pooling
- Lazy loading of relationships

### Memory Management
- External file storage for large items
- Limited clipboard history (max_items)
- Streaming for large imports/exports
- Garbage collection for old items

### UI Responsiveness
- Async clipboard monitoring
- Background threads for heavy operations
- Pagination in item lists
- Lazy rendering in GUI

## Testing Strategy

### Unit Tests
- Individual module testing
- Mock external dependencies
- Fast execution (<1s per test)
- High coverage (>85% target)

### Integration Tests
- End-to-end workflows
- Real database (temporary)
- Multiple component interaction
- Edge case coverage

### UI Tests
- pytest-qt for GUI testing
- QTest for user interactions
- Screenshot comparisons
- Keyboard shortcut validation

## Security Model

### Threat Model
- **Local access only**: No network features in Sprint 1
- **User data privacy**: Sensitive content detection
- **System permissions**: Respect OS security
- **Password protection**: Optional encryption

### Mitigation Strategies
- Application blocklist for password managers
- Auto-clear rules for sensitive content
- URL sanitization for tracking removal
- System keychain for credentials

## Future Architecture (Sprint 2)

Planned enhancements:
- Plugin system with dynamic loading
- Cloud sync with E2E encryption
- Full-text search index (Whoosh/FTS5)
- AI features (embeddings, summarization)
- Multi-device coordination
- Advanced automation (scripting engine)

## Development Guidelines

### Code Style
- Black for formatting (line length 100)
- Ruff for linting
- Mypy for type checking
- Google-style docstrings

### Module Organization
- One class per file (with related utilities)
- `__init__.py` exports public API
- Private functions prefixed with `_`
- Constants in UPPER_CASE

### Error Handling
- Explicit error types
- Logging with context
- User-friendly error messages
- Graceful degradation

### Logging
- Structured logging with context
- Performance timing for slow operations
- Debug logs for troubleshooting
- No sensitive data in logs

## Contributing

See `CONTRIBUTING.md` for:
- Development setup
- Code review process
- Testing requirements
- Documentation standards
