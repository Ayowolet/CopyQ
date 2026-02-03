# CopyQ-NG API Reference

Python API reference for programmatic access to CopyQ-NG.

## Core Modules

### Item Manager

```python
from copyqng.core.item_manager import get_item_manager

manager = get_item_manager()

# Add item
data = {"text/plain": b"Hello, World!"}
item = manager.add_item(data, tab_name="clipboard")

# Get item
item = manager.get_item(item_id=1)

# Search items
results = manager.search_items(
    query="hello",
    tab_name="clipboard",
    is_pinned=True,
    limit=50
)

# Delete item
success = manager.delete_item(item_id=1)
```

### Tab Manager

```python
from copyqng.core.tab_manager import get_tab_manager

manager = get_tab_manager()

# Create tab
tab = manager.create_tab("My Tab", icon="star")

# List tabs
tabs = manager.list_tabs()

# Get active tab
active = manager.get_active_tab()

# Set active tab
manager.set_active_tab("My Tab")
```

### Search Engine

```python
from copyqng.core.search import SearchEngine, SearchFilter
from copyqng.utils.content_detection import ContentType
from datetime import datetime

engine = SearchEngine()

# Create filter
filter = SearchFilter(
    query="example",
    content_type=ContentType.CODE,
    date_from=datetime(2026, 1, 1),
    is_pinned=True,
    min_size=100,
    max_size=10000
)

# Search
results = engine.search(filter, limit=100)

# Regex search
results = engine.search_by_regex(r"\\b\\d{3}-\\d{4}\\b")
```

## Automation

### Triggers

```python
from copyqng.automation import Trigger, TriggerEvent, TriggerManager

manager = TriggerManager()

# Define action
def on_clipboard_change(event_data):
    item_id = event_data.get("item_id")
    print(f"New item: {item_id}")

# Create trigger
trigger = Trigger(
    name="my_trigger",
    event=TriggerEvent.CLIPBOARD_CHANGE,
    action=on_clipboard_change,
    enabled=True
)

# Register trigger
manager.add_trigger(trigger)

# Emit event
manager.emit_event(TriggerEvent.CLIPBOARD_CHANGE, {"item_id": 123})
```

### Actions

```python
from copyqng.automation import Action, ActionType, ActionExecutor

executor = ActionExecutor()

# URL sanitization
action = Action("sanitize", ActionType.SANITIZE_URL)
result = action.execute({"item_id": 1})

# Auto-tagging
action = Action("auto_tag", ActionType.AUTO_TAG)
result = action.execute({"item_id": 1})

# Code formatting
action = Action("format", ActionType.FORMAT_CODE, {"formatter": "black"})
result = action.execute({"item_id": 1})
```

### Keyboard Shortcuts

```python
from copyqng.automation import ShortcutManager

manager = ShortcutManager()

# Register shortcut
def show_history():
    print("Showing history")

manager.register("<cmd>+<shift>+v", show_history)

# Start listening
manager.start()

# Stop listening
manager.stop()
```

## Security

### Vault

```python
from copyqng.security import get_vault

vault = get_vault()

# Setup vault
vault.setup("my_master_password")

# Unlock vault
if vault.unlock("my_master_password"):
    # Encrypt data
    encrypted = vault.encrypt(b"sensitive data")

    # Decrypt data
    decrypted = vault.decrypt(encrypted)

    # Lock vault
    vault.lock()
```

### Sanitizer

```python
from copyqng.security import get_sanitizer

sanitizer = get_sanitizer()

# Sanitize URL
clean_url = sanitizer.sanitize_url(
    "https://example.com?utm_source=test&fbclid=123"
)
# Result: "https://example.com"

# Detect sensitive content
sensitive_types = sanitizer.detect_sensitive("password: secret123")
# Result: ["password"]

# Check if app should be blocked
blocked = sanitizer.should_block("1Password")
# Result: True (if in blocked_apps config)
```

## Developer Tools

### Syntax Highlighting

```python
from copyqng.utils.dev_tools import highlight_code

code = 'print("Hello, World!")'
html, language = highlight_code(code, "python")
# Result: (highlighted HTML, "Python")

# Auto-detect language
html, language = highlight_code(code)
```

### Code Formatting

```python
from copyqng.utils.dev_tools import format_python, format_json, format_xml

# Format Python
success, result = format_python('def hello():pass')

# Format JSON
success, result = format_json('{"name":"John","age":30}')

# Format XML
success, result = format_xml('<root><item>value</item></root>')
```

### Validation

```python
from copyqng.utils.dev_tools import validate_json, validate_xml

# Validate JSON
is_valid, message = validate_json('{"name": "John"}')

# Validate XML
is_valid, message = validate_xml('<root><item/></root>')
```

### Diff Generation

```python
from copyqng.utils.dev_tools import generate_diff

text1 = "Hello\\nWorld"
text2 = "Hello\\nPython"

# Unified diff
diff = generate_diff(text1, text2, format="unified")

# Side-by-side diff (HTML)
html = generate_diff(text1, text2, format="side-by-side")
```

## Content Detection

```python
from copyqng.utils.content_detection import (
    detect_content_types,
    detect_language,
    is_sensitive_content,
    ContentType
)

text = "Visit https://example.com or email test@example.com"

# Detect content types
types = detect_content_types(text)
# Result: {ContentType.URL, ContentType.EMAIL}

# Check for specific type
if ContentType.URL in types:
    print("Contains URL")

# Detect code language
code = "def hello(): print('hi')"
language = detect_language(code)
# Result: "python"

# Check for sensitive content
sensitive = is_sensitive_content("password: secret123")
# Result: True
```

## Storage

### Repositories

```python
from copyqng.storage.repositories import ItemRepository, TabRepository, TagRepository

# Item Repository
with ItemRepository() as repo:
    # Get item
    item = repo.get_by_id(1)

    # Get item data
    data = repo.get_item_data(1, "text/plain")

    # List items by tab
    items = repo.list_by_tab(tab_id=1, limit=50)

    # Search items
    items = repo.search(query="hello", tab_id=1, limit=20)

# Tab Repository
with TabRepository() as repo:
    # Create tab
    tab = repo.create("My Tab", icon="star")

    # Get by name
    tab = repo.get_by_name("My Tab")

    # List all
    tabs = repo.list_all()

# Tag Repository
with TagRepository() as repo:
    # Add tag
    repo.add_tag(item_id=1, tag="important")

    # Get tags
    tags = repo.get_item_tags(item_id=1)

    # Remove tag
    repo.remove_tag(item_id=1, tag="important")
```

## Configuration

```python
from copyqng.config.settings import get_settings

settings = get_settings()

# Access settings
max_items = settings.max_items
db_path = settings.get_database_path()
config_dir = settings.get_config_dir()

# Check features
if settings.enable_encryption:
    # Use encryption

if settings.enable_url_sanitization:
    # Sanitize URLs
```

## GUI Components

### Main Window

```python
from copyqng.ui.main_window import MainWindow, run_gui
from PyQt6.QtWidgets import QApplication
import sys

# Run GUI application
exit_code = run_gui()

# Or create manually
app = QApplication(sys.argv)
window = MainWindow()
window.show()
sys.exit(app.exec())
```

### Enhanced Preview

```python
from copyqng.ui.enhanced_preview import EnhancedPreviewPane

preview = EnhancedPreviewPane()
preview.show_item(item_id=1)  # Auto-highlights code
```

## CLI Integration

```python
from copyqng.cli import cli

# Programmatically run CLI commands
from click.testing import CliRunner

runner = CliRunner()
result = runner.invoke(cli, ['list', '--limit', '10'])
print(result.output)
```

## Logging

```python
from copyqng.utils.logger import get_logger, configure_logging

# Configure logging
configure_logging(
    log_level="DEBUG",
    log_format="console",
    log_file=None
)

# Get logger
logger = get_logger(__name__)

# Log with context
logger.info("operation_complete", item_id=123, duration_ms=45)

# Performance timing
from copyqng.utils.logger import log_performance

@log_performance
def slow_operation():
    # ... operation ...
    pass
```

## Error Handling

```python
from copyqng.security import VaultError
from copyqng.storage.repositories import RepositoryError

try:
    vault.unlock("wrong_password")
except VaultError as e:
    print(f"Vault error: {e}")

try:
    with ItemRepository() as repo:
        item = repo.get_by_id(999999)
except RepositoryError as e:
    print(f"Repository error: {e}")
```

## Testing Utilities

```python
import pytest
from tests.conftest import test_db, default_tab, sample_items

def test_my_feature(test_db, default_tab):
    # test_db provides isolated database
    # default_tab provides a test tab

    from copyqng.core.item_manager import get_item_manager
    manager = get_item_manager()

    data = {"text/plain": b"test"}
    item = manager.add_item(data, tab_name=default_tab.name)

    assert item is not None
```

## Complete Example

```python
from copyqng.core.item_manager import get_item_manager
from copyqng.core.search import SearchEngine, SearchFilter
from copyqng.utils.content_detection import ContentType
from copyqng.automation import Trigger, TriggerEvent, get_trigger_manager

# Add items
manager = get_item_manager()
data = {"text/plain": b"https://example.com?utm_source=test"}
item = manager.add_item(data, auto_tag=True)

# Search for URLs
engine = SearchEngine()
filter = SearchFilter(content_type=ContentType.URL)
results = engine.search(filter)

# Set up automation
def on_new_item(event_data):
    item_id = event_data["item_id"]
    print(f"New item added: {item_id}")

trigger = Trigger(
    name="notify_new",
    event=TriggerEvent.ITEM_ADDED,
    action=on_new_item
)

trigger_manager = get_trigger_manager()
trigger_manager.add_trigger(trigger)

# Emit event
trigger_manager.emit_event(
    TriggerEvent.ITEM_ADDED,
    {"item_id": item.id}
)
```

For more examples, see the `examples/` directory and user guide.
