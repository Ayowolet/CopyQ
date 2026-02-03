"""Command-line interface commands for CopyQ-NG.

This module provides a Click-based CLI that mirrors CopyQ's command structure.
"""

import json
import sys
from pathlib import Path
from typing import Optional

import click
import pyperclip

from copyqng.config.settings import get_settings
from copyqng.core.item_manager import get_item_manager
from copyqng.core.tab_manager import get_tab_manager
from copyqng.storage.importers.copyq_json import import_copyq_json
from copyqng.storage.repositories import ItemRepository, TabRepository
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


@click.group(invoke_without_command=True)
@click.option("--version", is_flag=True, help="Show version and exit")
@click.option("--json", "json_output", is_flag=True, help="Output in JSON format")
@click.pass_context
def cli(ctx: click.Context, version: bool, json_output: bool) -> None:
    """CopyQ-NG - Next Generation Clipboard Manager."""
    ctx.ensure_object(dict)
    ctx.obj["json_output"] = json_output

    if version:
        settings = get_settings()
        if json_output:
            click.echo(json.dumps({"version": settings.app_version}))
        else:
            click.echo(f"CopyQ-NG v{settings.app_version}")
        ctx.exit(0)

    # If no command provided, show help
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())


@cli.command()
@click.argument("text", nargs=-1)
@click.option("--tab", default=None, help="Tab name to add to")
@click.pass_context
def add(ctx: click.Context, text: tuple, tab: Optional[str]) -> None:
    """Add text item to clipboard history.

    If no text provided, reads from stdin.
    """
    try:
        # Get text from arguments or stdin
        if text:
            content = " ".join(text)
        else:
            content = sys.stdin.read()

        if not content:
            _error(ctx, "No content provided")
            ctx.exit(1)

        # Add to clipboard history
        item_manager = get_item_manager()
        tab_manager = get_tab_manager()
        data = {"text/plain": content.encode("utf-8")}

        item = item_manager.add_item(data, tab_name=tab)

        if item:
            # Get tab name before session closes
            target_tab = tab or tab_manager.get_active_tab().name
            _success(ctx, {"id": item.id, "tab": target_tab, "hash": item.content_hash})
        else:
            _error(ctx, "Failed to add item")
            ctx.exit(1)

    except Exception as e:
        _error(ctx, str(e))
        logger.error("cli_add_failed", error=str(e), exc_info=True)
        ctx.exit(1)


@cli.command()
@click.argument("index", type=int)
@click.option("--tab", default=None, help="Tab name to read from")
@click.pass_context
def read(ctx: click.Context, index: int, tab: Optional[str]) -> None:
    """Read item at INDEX from clipboard history."""
    try:
        with ItemRepository() as repo:
            # Get tab
            tab_manager = get_tab_manager()
            if tab:
                tab_obj = tab_manager.get_tab(tab)
                if not tab_obj:
                    _error(ctx, f"Tab '{tab}' not found")
                    ctx.exit(1)
                tab_id = tab_obj.id
            else:
                tab_obj = tab_manager.get_active_tab()
                tab_id = tab_obj.id

            # Get items in tab
            items = repo.list_by_tab(tab_id, limit=index + 1)

            if index < 0 or index >= len(items):
                _error(ctx, f"Index {index} out of range (0-{len(items) - 1})")
                ctx.exit(1)

            item = items[index]

            # Get item data
            item_data = repo.get_item_data(item.id, "text/plain")

            if not item_data or "text/plain" not in item_data:
                _error(ctx, "Item has no text content")
                ctx.exit(1)

            content = item_data["text/plain"].decode("utf-8", errors="ignore")

            if ctx.obj.get("json_output"):
                output = {
                    "id": item.id,
                    "index": index,
                    "content": content,
                    "created_at": item.created_at.isoformat(),
                    "is_pinned": item.is_pinned,
                    "is_favorite": item.is_favorite,
                }
                click.echo(json.dumps(output, indent=2))
            else:
                click.echo(content)

    except Exception as e:
        _error(ctx, str(e))
        logger.error("cli_read_failed", error=str(e), exc_info=True)
        ctx.exit(1)


@cli.command()
@click.argument("tab_name", required=False)
@click.option("--limit", type=int, default=20, help="Maximum items to list")
@click.pass_context
def list(ctx: click.Context, tab_name: Optional[str], limit: int) -> None:
    """List items in clipboard history.

    If TAB_NAME provided, list items in that tab. Otherwise, list active tab.
    """
    try:
        tab_manager = get_tab_manager()

        # Get tab
        if tab_name:
            tab = tab_manager.get_tab(tab_name)
            if not tab:
                _error(ctx, f"Tab '{tab_name}' not found")
                ctx.exit(1)
        else:
            tab = tab_manager.get_active_tab()

        # Get items
        with ItemRepository() as repo:
            items = repo.list_by_tab(tab.id, limit=limit)

            if ctx.obj.get("json_output"):
                output = []
                for idx, item in enumerate(items):
                    item_data = repo.get_item_data(item.id, "text/plain")
                    preview = ""
                    if item_data and "text/plain" in item_data:
                        text = item_data["text/plain"].decode("utf-8", errors="ignore")
                        preview = text[:100] + ("..." if len(text) > 100 else "")

                    output.append(
                        {
                            "index": idx,
                            "id": item.id,
                            "preview": preview,
                            "created_at": item.created_at.isoformat(),
                            "is_pinned": item.is_pinned,
                            "is_favorite": item.is_favorite,
                            "source_app": item.source_app,
                        }
                    )
                click.echo(json.dumps(output, indent=2))
            else:
                click.echo(f"Items in tab '{tab.name}' ({len(items)} total):")
                click.echo()
                for idx, item in enumerate(items):
                    # Get preview
                    item_data = repo.get_item_data(item.id, "text/plain")
                    preview = ""
                    if item_data and "text/plain" in item_data:
                        text = item_data["text/plain"].decode("utf-8", errors="ignore")
                        preview = text.replace("\n", " ")[:60] + ("..." if len(text) > 60 else "")

                    flags = []
                    if item.is_pinned:
                        flags.append("📌")
                    if item.is_favorite:
                        flags.append("⭐")

                    flag_str = " " + "".join(flags) if flags else ""
                    click.echo(f"  [{idx}] {preview}{flag_str}")

    except Exception as e:
        _error(ctx, str(e))
        logger.error("cli_list_failed", error=str(e), exc_info=True)
        ctx.exit(1)


@cli.command()
@click.argument("name", required=False)
@click.pass_context
def tab(ctx: click.Context, name: Optional[str]) -> None:
    """Get or set active tab.

    If NAME provided, set as active tab. Otherwise, show current active tab.
    """
    try:
        tab_manager = get_tab_manager()

        if name:
            # Set active tab
            tab_obj = tab_manager.get_tab(name)
            if not tab_obj:
                _error(ctx, f"Tab '{name}' not found")
                ctx.exit(1)

            tab_manager.set_active_tab(name)

            if ctx.obj.get("json_output"):
                click.echo(json.dumps({"active_tab": name}))
            else:
                click.echo(f"Active tab set to: {name}")
        else:
            # Get active tab
            active_tab = tab_manager.get_active_tab()

            if ctx.obj.get("json_output"):
                # List all tabs with active marked
                all_tabs = tab_manager.list_tabs()
                output = {
                    "active": active_tab.name,
                    "tabs": [
                        {
                            "name": t.name,
                            "icon": t.icon,
                            "max_items": t.max_items,
                            "is_active": t.id == active_tab.id,
                        }
                        for t in all_tabs
                    ],
                }
                click.echo(json.dumps(output, indent=2))
            else:
                click.echo(f"Active tab: {active_tab.name}")

    except Exception as e:
        _error(ctx, str(e))
        logger.error("cli_tab_failed", error=str(e), exc_info=True)
        ctx.exit(1)


@cli.command()
@click.argument("query")
@click.option("--tab", default=None, help="Tab name to search in")
@click.option("--limit", type=int, default=20, help="Maximum results")
@click.pass_context
def search(ctx: click.Context, query: str, tab: Optional[str], limit: int) -> None:
    """Search clipboard history for QUERY."""
    try:
        item_manager = get_item_manager()

        # Validate tab if specified
        if tab:
            tab_manager = get_tab_manager()
            tab_obj = tab_manager.get_tab(tab)
            if not tab_obj:
                _error(ctx, f"Tab '{tab}' not found")
                ctx.exit(1)

        # Search
        results = item_manager.search_items(query=query, tab_name=tab, limit=limit)

        if ctx.obj.get("json_output"):
            with ItemRepository() as repo:
                output = []
                for item in results:
                    item_data = repo.get_item_data(item.id, "text/plain")
                    preview = ""
                    if item_data and "text/plain" in item_data:
                        text = item_data["text/plain"].decode("utf-8", errors="ignore")
                        preview = text[:100] + ("..." if len(text) > 100 else "")

                    output.append(
                        {
                            "id": item.id,
                            "preview": preview,
                            "created_at": item.created_at.isoformat(),
                            "tab": item.tab.name,
                        }
                    )
                click.echo(json.dumps(output, indent=2))
        else:
            click.echo(f"Found {len(results)} results for '{query}':")
            click.echo()
            with ItemRepository() as repo:
                for item in results:
                    item_data = repo.get_item_data(item.id, "text/plain")
                    preview = ""
                    if item_data and "text/plain" in item_data:
                        text = item_data["text/plain"].decode("utf-8", errors="ignore")
                        preview = text.replace("\n", " ")[:60] + ("..." if len(text) > 60 else "")

                    click.echo(f"  [{item.tab.name}] {preview}")

    except Exception as e:
        _error(ctx, str(e))
        logger.error("cli_search_failed", error=str(e), exc_info=True)
        ctx.exit(1)


@cli.command()
@click.pass_context
def clipboard(ctx: click.Context) -> None:
    """Get current clipboard content."""
    try:
        content = pyperclip.paste()

        if ctx.obj.get("json_output"):
            click.echo(json.dumps({"content": content}))
        else:
            click.echo(content)

    except Exception as e:
        _error(ctx, str(e))
        logger.error("cli_clipboard_failed", error=str(e), exc_info=True)
        ctx.exit(1)


@cli.command()
@click.argument("text", nargs=-1)
@click.pass_context
def copy(ctx: click.Context, text: tuple) -> None:
    """Set clipboard content to TEXT.

    If no text provided, reads from stdin.
    """
    try:
        # Get text from arguments or stdin
        if text:
            content = " ".join(text)
        else:
            content = sys.stdin.read()

        if not content:
            _error(ctx, "No content provided")
            ctx.exit(1)

        pyperclip.copy(content)

        _success(ctx, {"status": "copied", "length": len(content)})

    except Exception as e:
        _error(ctx, str(e))
        logger.error("cli_copy_failed", error=str(e), exc_info=True)
        ctx.exit(1)


@cli.command("import")
@click.argument("file", type=click.Path(exists=True, path_type=Path))
@click.pass_context
def import_cmd(ctx: click.Context, file: Path) -> None:
    """Import clipboard history from CopyQ JSON export."""
    try:

        def progress_callback(current: int, total: int, message: str) -> None:
            if not ctx.obj.get("json_output"):
                click.echo(f"\r{message} ({current}/{total})", nl=False)

        result = import_copyq_json(file, progress_callback)

        if not ctx.obj.get("json_output"):
            click.echo()  # New line after progress

        _success(ctx, result)

    except Exception as e:
        _error(ctx, str(e))
        logger.error("cli_import_failed", error=str(e), exc_info=True)
        ctx.exit(1)


@cli.command("export")
@click.argument("file", type=click.Path(path_type=Path))
@click.option("--tab", default=None, help="Tab name to export (all if not specified)")
@click.pass_context
def export_cmd(ctx: click.Context, file: Path, tab: Optional[str]) -> None:
    """Export clipboard history to JSON file."""
    try:
        tab_manager = get_tab_manager()

        # Get tabs to export
        if tab:
            tabs = [tab_manager.get_tab(tab)]
            if not tabs[0]:
                _error(ctx, f"Tab '{tab}' not found")
                ctx.exit(1)
        else:
            tabs = tab_manager.list_tabs()

        # Build export data
        export_data = {"version": "1.0", "tabs": []}

        with ItemRepository() as repo:
            for tab_obj in tabs:
                items = repo.list_by_tab(tab_obj.id, limit=10000)

                tab_data = {
                    "name": tab_obj.name,
                    "icon": tab_obj.icon,
                    "max_items": tab_obj.max_items,
                    "items": [],
                }

                for item in items:
                    item_data = repo.get_item_data(item.id)

                    # Convert bytes to base64
                    import base64

                    data_encoded = {}
                    for mime_type, content in item_data.items():
                        data_encoded[mime_type] = base64.b64encode(content).decode("ascii")

                    tab_data["items"].append(
                        {
                            "content_hash": item.content_hash,
                            "created_at": item.created_at.isoformat(),
                            "is_pinned": item.is_pinned,
                            "is_favorite": item.is_favorite,
                            "source_app": item.source_app,
                            "data": data_encoded,
                        }
                    )

                export_data["tabs"].append(tab_data)

        # Write to file
        with open(file, "w") as f:
            json.dump(export_data, f, indent=2)

        _success(
            ctx,
            {
                "file": str(file),
                "tabs": len(export_data["tabs"]),
                "items": sum(len(t["items"]) for t in export_data["tabs"]),
            },
        )

    except Exception as e:
        _error(ctx, str(e))
        logger.error("cli_export_failed", error=str(e), exc_info=True)
        ctx.exit(1)


@cli.command()
@click.argument("key", required=False)
@click.argument("value", required=False)
@click.pass_context
def config(ctx: click.Context, key: Optional[str], value: Optional[str]) -> None:
    """Get or set configuration options.

    With no arguments, list all config options.
    With KEY, show that config value.
    With KEY and VALUE, set that config value.
    """
    try:
        settings = get_settings()

        if key is None:
            # List all config
            config_dict = settings.model_dump()

            if ctx.obj.get("json_output"):
                click.echo(json.dumps(config_dict, indent=2, default=str))
            else:
                click.echo("Configuration:")
                for k, v in sorted(config_dict.items()):
                    click.echo(f"  {k}: {v}")

        elif value is None:
            # Get single config
            if not hasattr(settings, key):
                _error(ctx, f"Unknown config key: {key}")
                ctx.exit(1)

            val = getattr(settings, key)

            if ctx.obj.get("json_output"):
                click.echo(json.dumps({key: val}, default=str))
            else:
                click.echo(f"{key}: {val}")

        else:
            # Set config (would need to persist to file)
            _error(ctx, "Setting config values not yet implemented")
            ctx.exit(1)

    except Exception as e:
        _error(ctx, str(e))
        logger.error("cli_config_failed", error=str(e), exc_info=True)
        ctx.exit(1)


def _success(ctx: click.Context, data: dict) -> None:
    """Output success message."""
    if ctx.obj.get("json_output"):
        output = {"status": "success", **data}
        click.echo(json.dumps(output, indent=2))
    else:
        # Pretty print for human
        for key, value in data.items():
            click.echo(f"{key}: {value}")


def _error(ctx: click.Context, message: str) -> None:
    """Output error message."""
    if ctx.obj.get("json_output"):
        output = {"status": "error", "message": message}
        click.echo(json.dumps(output, indent=2), err=True)
    else:
        click.echo(f"Error: {message}", err=True)


if __name__ == "__main__":
    cli(obj={})
