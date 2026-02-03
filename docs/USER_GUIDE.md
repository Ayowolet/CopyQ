# CopyQ-NG User Guide

Complete guide to using CopyQ-NG - Next Generation Clipboard Manager

## Table of Contents

1. [Installation](#installation)
2. [Quick Start](#quick-start)
3. [Basic Usage](#basic-usage)
4. [CLI Commands](#cli-commands)
5. [GUI Features](#gui-features)
6. [Security Features](#security-features)
7. [Automation](#automation)
8. [Advanced Features](#advanced-features)
9. [Troubleshooting](#troubleshooting)

## Installation

### Requirements
- Python 3.11 or higher
- Poetry for dependency management

### Install from Source

```bash
# Clone the repository
git clone https://github.com/Ayowolet/copyq-ng.git
cd copyq-ng

# Install dependencies
poetry install

# Run the application
poetry run copyqng
```

### Configuration

CopyQ-NG stores its configuration and data in platform-specific locations:

- **macOS**: `~/Library/Application Support/CopyQ-NG/`
- **Linux**: `~/.config/CopyQ-NG/`
- **Windows**: `%APPDATA%\CopyQ-NG\`

Configuration files:
- `copyqng.db` - SQLite database
- `data/` - External data storage for large items
- `scripts/` - Custom automation scripts

## Quick Start

### Launch the Application

**Interactive REPL** (default):
```bash
poetry run copyqng
```

**GUI Mode**:
```bash
poetry run copyqng --gui
```

**CLI Commands**:
```bash
poetry run copyqng add "Hello, World!"
poetry run copyqng list
poetry run copyqng read 0
```

## Basic Usage

### Adding Items

**Via CLI**:
```bash
copyqng add "Text to add"
copyqng add < file.txt  # From file
echo "Hello" | copyqng add  # From pipe
```

**Via GUI**:
- Items are automatically captured from system clipboard
- Use Edit → Copy or Ctrl+C on any item to copy

### Viewing Items

**Via CLI**:
```bash
copyqng list --limit 20
copyqng read 0  # Read first item
copyqng --json list  # JSON output
```

**Via GUI**:
- Browse items in the main list
- Click any item to preview
- Use arrow keys for navigation

### Searching

```bash
copyqng search "keyword"
copyqng search "pattern" --tab favorites
```

## CLI Commands

### copyqng add
Add text to clipboard history.

```bash
copyqng add [TEXT]
copyqng add --tab TAB_NAME [TEXT]
```

### copyqng read
Read item at index.

```bash
copyqng read INDEX
copyqng read INDEX --tab TAB_NAME
```

### copyqng list
List items in clipboard history.

```bash
copyqng list
copyqng list [TAB_NAME]
copyqng list --limit 50
```

### copyqng tab
Get or set active tab.

```bash
copyqng tab           # Show active tab
copyqng tab favorites # Switch to favorites tab
```

### copyqng search
Search clipboard history.

```bash
copyqng search QUERY
copyqng search QUERY --tab TAB_NAME --limit 20
```

### copyqng clipboard
Get current clipboard content.

```bash
copyqng clipboard
```

### copyqng copy
Set clipboard content.

```bash
copyqng copy "Text to copy"
echo "Hello" | copyqng copy
```

### copyqng import
Import from CopyQ JSON export.

```bash
copyqng import copyq_export.json
```

### copyqng export
Export clipboard history to JSON.

```bash
copyqng export backup.json
copyqng export backup.json --tab favorites
```

### copyqng config
View or modify configuration.

```bash
copyqng config                # List all config
copyqng config max_items      # Show specific config
```

## GUI Features

### Main Window

The main window consists of:
- **Menu bar** - File, Edit, View, Tools, Help
- **Toolbar** - Quick access to common actions
- **Item browser** - List of clipboard items
- **Preview pane** - Content preview
- **Status bar** - Application status

### Keyboard Shortcuts

Global shortcuts (work outside the app):
- `Cmd+Shift+V` - Show clipboard history
- `Cmd+Shift+1-9` - Paste items 1-9

Application shortcuts:
- `Cmd+C` or `Ctrl+C` - Copy selected item
- `Delete` - Delete selected item
- `Cmd+P` - Pin/unpin item
- `Cmd+F` - Add to favorites
- `F9` - Toggle preview pane
- `Cmd+F` or `Ctrl+F` - Search
- `Cmd+Q` or `Ctrl+Q` - Quit

### Context Menu

Right-click any item for options:
- Copy
- Delete
- Toggle Pin
- Toggle Favorite
- Add Tag
- Add Note

### System Tray

The system tray icon provides:
- Show/Hide window
- Recent items (last 10)
- Enable/Disable monitoring
- Exit

## Security Features

### Encrypted Vault

Protect sensitive clipboard items with encryption.

**Setup**:
1. Open Tools → Vault
2. Create master password
3. Mark items as encrypted

**Usage**:
- Encrypted items require unlock to view
- Vault auto-locks after timeout
- Uses AES-256-GCM encryption

### URL Sanitization

Automatically removes tracking parameters from URLs.

**Tracking parameters removed**:
- `utm_*` (Google Analytics)
- `fbclid` (Facebook)
- `gclid` (Google)
- `mc_*` (Mailchimp)
- And 30+ more

**Enable**:
Set `enable_url_sanitization = true` in config

### Auto-Clear Rules

Automatically delete sensitive items.

**Rule types**:
- Time-based: Clear after N minutes
- Content-based: Clear if contains sensitive patterns
- App-based: Clear items from specific apps

**Configuration**:
```python
auto_clear_after_minutes = 60
blocked_apps = ["1Password", "LastPass"]
```

### Application Blocking

Block clipboard monitoring from specific apps:

```python
blocked_apps = [
    "1Password",
    "LastPass",
    "KeePass"
]
```

## Automation

### Triggers

Triggers execute actions when events occur.

**Available Events**:
- `clipboard_change` - New clipboard content
- `item_added` - Item added to database
- `app_start` - Application startup
- `app_exit` - Application shutdown

### Custom Scripts

Place Python scripts in `~/.config/CopyQ-NG/scripts/`

**Example Script** (`auto_tag.py`):
```python
from copyqng.automation import Trigger, TriggerEvent, Action, ActionType

def register(trigger_manager):
    def on_item_added(event_data):
        item_id = event_data.get("item_id")
        action = Action("auto_tag", ActionType.AUTO_TAG)
        action.execute({"item_id": item_id})

    trigger = Trigger(
        name="auto_tag_items",
        event=TriggerEvent.ITEM_ADDED,
        action=on_item_added
    )
    trigger_manager.add_trigger(trigger)
```

### Predefined Actions

- `sanitize_url` - Remove tracking parameters
- `format_code` - Format code snippets
- `auto_tag` - Automatically tag by content type
- `send_to_app` - Send to external application
- `run_command` - Execute shell command
- `show_notification` - Display system notification

## Advanced Features

### Syntax Highlighting

Automatic syntax highlighting for 500+ languages:
- Python, JavaScript, Java, C/C++, Go, Rust
- JSON, XML, HTML, CSS, Markdown, YAML
- SQL, Shell, Ruby, PHP, and many more

### Code Formatting

Format code snippets:
- Python with `black`
- JSON with indentation
- XML with proper structure

### Content Detection

Automatic detection of:
- URLs
- Email addresses
- Phone numbers
- Code snippets (with language detection)
- JSON/XML
- File paths
- IP addresses
- Sensitive content (passwords, API keys, credit cards)

### Advanced Search

Multi-criteria search with filters:
- Text query
- Content type (code, email, url, etc.)
- Date range
- Size range
- Source application
- Pin/favorite status
- Tags

**Example**:
```python
from copyqng.core.search import SearchEngine, SearchFilter
from copyqng.utils.content_detection import ContentType

engine = SearchEngine()
filter = SearchFilter(
    query="example",
    content_type=ContentType.CODE,
    date_from=datetime(2026, 1, 1),
    is_pinned=True
)
results = engine.search(filter, limit=50)
```

### Developer Tools

**JSON Validation**:
```python
from copyqng.utils.dev_tools import validate_json
is_valid, message = validate_json(json_text)
```

**Code Highlighting**:
```python
from copyqng.utils.dev_tools import highlight_code
html, language = highlight_code(code, "python")
```

**Diff Generation**:
```python
from copyqng.utils.dev_tools import generate_diff
diff = generate_diff(text1, text2, format="unified")
```

## Troubleshooting

### Application Won't Start

1. Check Python version: `python --version` (must be 3.11+)
2. Reinstall dependencies: `poetry install`
3. Check logs: `copyqng logs`

### Database Errors

1. Check database path in config
2. Ensure write permissions
3. Try rebuilding: Delete `copyqng.db` and restart

### Clipboard Not Monitoring

1. Check system permissions (macOS: System Preferences → Security)
2. Verify monitoring is enabled (System Tray → Enable Monitoring)
3. Check blocked apps list in config

### GUI Won't Launch

1. Check PyQt6 installation: `poetry show pyqt6`
2. Try offscreen platform: `QT_QPA_PLATFORM=offscreen copyqng --gui`
3. Check for conflicting Qt installations

### Performance Issues

1. Reduce max_items in config
2. Clear old items: Tools → Clear History
3. Check external data directory size
4. Disable syntax highlighting for large items

### Getting Help

- GitHub Issues: https://github.com/Ayowolet/copyq-ng/issues
- Documentation: https://github.com/Ayowolet/copyq-ng/docs
- Config Reference: `copyqng config`

## Configuration Reference

Key configuration options:

```python
# Application
app_version = "1.0.0"
debug = false

# Database
max_items = 200
item_data_threshold = 1024  # Store externally if larger

# Clipboard
clipboard_check_interval_ms = 100

# Security
enable_encryption = false
auto_clear_after_minutes = 0  # 0 = disabled
enable_url_sanitization = true
blocked_apps = []

# UI
theme = "auto"  # dark, light, auto

# Logging
log_level = "INFO"
log_format = "console"  # console, json
```

## Tips & Tricks

1. **Quick Paste**: Use `Cmd+Shift+1` through `9` to paste recent items
2. **Pin Important Items**: Pinned items won't be auto-cleared
3. **Use Tags**: Organize items with custom tags
4. **JSON Export**: Regular backups with `copyqng export`
5. **Custom Scripts**: Automate workflows with trigger scripts
6. **Search Operators**: Use quotes for exact matches
7. **Keyboard Navigation**: Arrow keys + Enter for quick access
