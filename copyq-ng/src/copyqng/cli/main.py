"""CopyQ-NG command-line interface."""
from __future__ import annotations
import asyncio
import csv
import json
import sys
from pathlib import Path
from typing import Optional
import typer
import structlog
from copyqng.app.settings import AppSettings

logger = structlog.get_logger(__name__)

app = typer.Typer(
    name="copyq-ng",
    help="CopyQ-NG -- Next-generation clipboard manager CLI.",
    invoke_without_command=True,
)


def _get_settings() -> AppSettings:
    """Load settings, trying YAML then defaults."""
    yaml_path = Path("config/default.yaml")
    if yaml_path.exists():
        return AppSettings.from_yaml(yaml_path)
    return AppSettings()


def _run_async(coro):  # type: ignore[no-untyped-def]
    """Convenience wrapper to run an awaitable from synchronous CLI code."""
    return asyncio.run(coro)


async def _get_repos(settings: AppSettings):  # type: ignore[no-untyped-def]
    """Create engine, session factory, and both repositories. Returns (engine, clip_repo, tab_repo)."""
    from copyqng.database.engine import create_engine_instance
    from copyqng.database.session import create_session_factory
    from copyqng.database.repositories.clipboard_repo import ClipboardRepository
    from copyqng.database.repositories.tab_repo import TabRepository

    engine = create_engine_instance(settings.database.url, pool_size=settings.database.pool_size)
    session_factory = create_session_factory(engine)
    clip_repo = ClipboardRepository(session_factory)
    tab_repo = TabRepository(session_factory)
    return engine, clip_repo, tab_repo


def _item_to_dict(item: object) -> dict:  # type: ignore[type-arg]
    """Convert a ClipboardItem ORM/model object to a plain dict for output."""
    fields = [
        "id", "content", "content_type", "source_app", "content_hash",
        "tab_id", "is_encrypted", "size_bytes", "created_at", "updated_at",
    ]
    result: dict = {}
    for f in fields:
        val = getattr(item, f, None)
        if val is not None and hasattr(val, "isoformat"):
            val = val.isoformat()
        result[f] = val
    return result


# --- Version / default callback ---
@app.callback(invoke_without_command=True)
def main(
    version: bool = typer.Option(False, "--version", "-V", help="Show version"),
    ctx: typer.Context = typer.Option(None),  # will be injected by typer
) -> None:
    """CopyQ-NG clipboard manager. Use a subcommand or --version."""
    if version:
        from copyqng import __version__
        typer.echo(f"CopyQ-NG {__version__}")
        raise typer.Exit()


# ---------------------------------------------------------------------------
# list-items
# ---------------------------------------------------------------------------
@app.command()
def list_items(
    tab: str = typer.Option("General", "--tab", "-t", help="Tab name"),
    limit: int = typer.Option(20, "--limit", "-l", help="Max items"),
    content_type: Optional[str] = typer.Option(None, "--type", "-T", help="Filter by type"),
    json_output: bool = typer.Option(False, "--json", help="Output as JSON"),
) -> None:
    """List clipboard items."""

    async def _run() -> None:  # type: ignore[return]
        settings = _get_settings()
        engine, clip_repo, tab_repo = await _get_repos(settings)
        try:
            # Resolve tab name to ID
            tab_obj = await tab_repo.get_by_name(tab)
            if tab_obj is None:
                typer.echo(f"Tab '{tab}' not found.", err=True)
                raise typer.Exit(code=1)
            items = await clip_repo.list_by_tab(tab_obj.id, limit=limit, content_type=content_type)
            if json_output:
                typer.echo(json.dumps([_item_to_dict(i) for i in items], indent=2, default=str))
            else:
                for item in items:
                    preview = (item.content or "")[:80].replace("\n", " ")
                    typer.echo(f"[{item.id}] ({item.content_type}) {preview}")
        finally:
            await engine.dispose()

    _run_async(_run())


# ---------------------------------------------------------------------------
# add
# ---------------------------------------------------------------------------
@app.command()
def add(
    content: Optional[str] = typer.Argument(None, help="Content to add (reads stdin if omitted)"),
    tab: str = typer.Option("General", "--tab", "-t"),
    content_type: Optional[str] = typer.Option(None, "--type", "-T"),
    tags: Optional[str] = typer.Option(None, "--tags", help="Comma-separated tags"),
) -> None:
    """Add an item to the clipboard database."""
    import hashlib
    from copyqng.models.clipboard_item import ClipboardItem

    async def _run() -> None:  # type: ignore[return]
        # Read from stdin when no positional argument supplied
        text = content
        if text is None:
            if sys.stdin.isatty():
                typer.echo("No content provided and stdin is a TTY. Pass content or pipe it in.", err=True)
                raise typer.Exit(code=1)
            text = sys.stdin.read()

        settings = _get_settings()
        engine, clip_repo, tab_repo = await _get_repos(settings)
        try:
            tab_obj = await tab_repo.get_or_create(tab)

            # Classify if no explicit type given
            actual_type: str
            if content_type:
                actual_type = content_type
            else:
                from copyqng.intelligence.classifier import ContentClassifier
                classifier = ContentClassifier()
                result = classifier.classify(text)
                actual_type = result.primary_type.value

            content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
            item = ClipboardItem(
                content=text,
                content_type=actual_type,
                content_hash=content_hash,
                size_bytes=len(text.encode("utf-8")),
                tab_id=tab_obj.id,
            )
            created = await clip_repo.create(item)
            typer.echo(f"Added item {created.id} to tab '{tab}' (type={actual_type}).")
        finally:
            await engine.dispose()

    _run_async(_run())


# ---------------------------------------------------------------------------
# get
# ---------------------------------------------------------------------------
@app.command()
def get(
    item_id: int = typer.Argument(..., help="Item ID"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Get a clipboard item by ID."""

    async def _run() -> None:  # type: ignore[return]
        settings = _get_settings()
        engine, clip_repo, _ = await _get_repos(settings)
        try:
            item = await clip_repo.get_by_id(item_id)
            if item is None:
                typer.echo(f"Item {item_id} not found.", err=True)
                raise typer.Exit(code=1)
            if json_output:
                typer.echo(json.dumps(_item_to_dict(item), indent=2, default=str))
            else:
                typer.echo(f"ID:           {item.id}")
                typer.echo(f"Type:         {item.content_type}")
                typer.echo(f"Tab:          {item.tab_id}")
                typer.echo(f"Encrypted:    {item.is_encrypted}")
                typer.echo(f"Size:         {item.size_bytes} bytes")
                typer.echo(f"Hash:         {item.content_hash}")
                typer.echo(f"Content:\n{item.content}")
        finally:
            await engine.dispose()

    _run_async(_run())


# ---------------------------------------------------------------------------
# delete
# ---------------------------------------------------------------------------
@app.command()
def delete(
    item_id: int = typer.Argument(..., help="Item ID"),
    force: bool = typer.Option(False, "--force", "-f", help="Skip confirmation"),
) -> None:
    """Delete a clipboard item."""

    async def _run() -> None:  # type: ignore[return]
        settings = _get_settings()
        engine, clip_repo, _ = await _get_repos(settings)
        try:
            item = await clip_repo.get_by_id(item_id)
            if item is None:
                typer.echo(f"Item {item_id} not found.", err=True)
                raise typer.Exit(code=1)
            if not force:
                preview = (item.content or "")[:60].replace("\n", " ")
                confirmed = typer.confirm(f"Delete item {item_id}: '{preview}'?")
                if not confirmed:
                    typer.echo("Aborted.")
                    raise typer.Exit(code=0)
            await clip_repo.delete(item_id)
            typer.echo(f"Deleted item {item_id}.")
        finally:
            await engine.dispose()

    _run_async(_run())


# ---------------------------------------------------------------------------
# search
# ---------------------------------------------------------------------------
@app.command()
def search(
    query: str = typer.Argument(..., help="Search query"),
    limit: int = typer.Option(20, "--limit", "-l"),
    fuzzy: bool = typer.Option(False, "--fuzzy", help="Enable fuzzy search"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Search clipboard items."""

    async def _run() -> None:  # type: ignore[return]
        settings = _get_settings()
        engine, clip_repo, _ = await _get_repos(settings)
        try:
            items = await clip_repo.search(query, limit=limit, fuzzy=fuzzy)
            if json_output:
                typer.echo(json.dumps([_item_to_dict(i) for i in items], indent=2, default=str))
            else:
                if not items:
                    typer.echo("No results.")
                for item in items:
                    preview = (item.content or "")[:80].replace("\n", " ")
                    typer.echo(f"[{item.id}] ({item.content_type}) {preview}")
        finally:
            await engine.dispose()

    _run_async(_run())


# ---------------------------------------------------------------------------
# tab sub-commands
# ---------------------------------------------------------------------------
tabs_app = typer.Typer(help="Manage tabs.")
app.add_typer(tabs_app, name="tab")


@tabs_app.command("list")
def tab_list() -> None:
    """List all tabs."""

    async def _run() -> None:  # type: ignore[return]
        settings = _get_settings()
        engine, _, tab_repo = await _get_repos(settings)
        try:
            all_tabs = await tab_repo.list_all()
            if not all_tabs:
                typer.echo("No tabs.")
            for t in all_tabs:
                typer.echo(f"  {t.id}: {t.name}")
        finally:
            await engine.dispose()

    _run_async(_run())


@tabs_app.command("add")
def tab_add(name: str = typer.Argument(...)) -> None:
    """Create a new tab."""

    async def _run() -> None:  # type: ignore[return]
        settings = _get_settings()
        engine, _, tab_repo = await _get_repos(settings)
        try:
            existing = await tab_repo.get_by_name(name)
            if existing is not None:
                typer.echo(f"Tab '{name}' already exists (id={existing.id}).")
                raise typer.Exit(code=0)
            created = await tab_repo.create(name)
            typer.echo(f"Created tab '{name}' (id={created.id}).")
        finally:
            await engine.dispose()

    _run_async(_run())


@tabs_app.command("delete")
def tab_delete(name: str = typer.Argument(...), force: bool = typer.Option(False, "-f")) -> None:
    """Delete a tab and all its items."""

    async def _run() -> None:  # type: ignore[return]
        settings = _get_settings()
        engine, clip_repo, tab_repo = await _get_repos(settings)
        try:
            tab_obj = await tab_repo.get_by_name(name)
            if tab_obj is None:
                typer.echo(f"Tab '{name}' not found.", err=True)
                raise typer.Exit(code=1)
            if not force:
                confirmed = typer.confirm(f"Delete tab '{name}' and all its items?")
                if not confirmed:
                    typer.echo("Aborted.")
                    raise typer.Exit(code=0)
            await clip_repo.delete_by_tab(tab_obj.id)
            await tab_repo.delete(tab_obj.id)
            typer.echo(f"Deleted tab '{name}'.")
        finally:
            await engine.dispose()

    _run_async(_run())


# ---------------------------------------------------------------------------
# export / import
# ---------------------------------------------------------------------------
@app.command()
def export(
    path: str = typer.Argument(..., help="Output file path"),
    format: str = typer.Option("json", "--format", "-f", help="json | csv"),
) -> None:
    """Export clipboard data."""
    from copyqng.utils.importers import export_json, export_csv

    async def _run() -> None:  # type: ignore[return]
        settings = _get_settings()
        engine, clip_repo, _ = await _get_repos(settings)
        try:
            items = await clip_repo.list_all()
            dicts = [_item_to_dict(i) for i in items]
            fmt = format.lower().strip()
            if fmt == "json":
                export_json(dicts, path)
            elif fmt == "csv":
                export_csv(dicts, path)
            else:
                typer.echo(f"Unsupported export format: '{format}'. Use json or csv.", err=True)
                raise typer.Exit(code=1)
            typer.echo(f"Exported {len(dicts)} items to {path} ({fmt}).")
        finally:
            await engine.dispose()

    _run_async(_run())


@app.command()
def import_data(
    path: str = typer.Argument(..., help="Input file path"),
    format: str = typer.Option("json", "--format", "-f", help="json | csv | copyq"),
) -> None:
    """Import clipboard data."""
    import hashlib
    from copyqng.utils.importers import import_json, import_csv, import_copyq_sqlite
    from copyqng.models.clipboard_item import ClipboardItem

    async def _run() -> None:  # type: ignore[return]
        settings = _get_settings()
        engine, clip_repo, tab_repo = await _get_repos(settings)
        try:
            fmt = format.lower().strip()
            if fmt == "json":
                raw_items = import_json(path)
            elif fmt == "csv":
                raw_items = import_csv(path)
            elif fmt == "copyq":
                raw_items = import_copyq_sqlite(path)
            else:
                typer.echo(f"Unsupported import format: '{format}'. Use json, csv, or copyq.", err=True)
                raise typer.Exit(code=1)

            # Ensure the default tab exists
            default_tab = await tab_repo.get_or_create("General")
            inserted = 0
            for raw in raw_items:
                content = str(raw.get("content", ""))
                content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
                # Deduplicate: skip if already present
                existing = await clip_repo.get_by_hash(content_hash)
                if existing is not None:
                    continue
                item = ClipboardItem(
                    content=content,
                    content_type=str(raw.get("content_type", "OTHER")),
                    content_hash=content_hash,
                    size_bytes=len(content.encode("utf-8")),
                    tab_id=int(raw.get("tab_id", default_tab.id)),
                )
                await clip_repo.create(item)
                inserted += 1
            typer.echo(f"Imported {inserted} item(s) from {path} ({fmt}). ({len(raw_items) - inserted} duplicates skipped.)")
        finally:
            await engine.dispose()

    _run_async(_run())


# ---------------------------------------------------------------------------
# monitor
# ---------------------------------------------------------------------------
@app.command()
def monitor(
    duration: Optional[int] = typer.Option(None, "--duration", "-d", help="Seconds to monitor (None=forever)"),
    quiet: bool = typer.Option(False, "--quiet", "-q"),
) -> None:
    """Start clipboard monitoring."""
    from copyqng.cli.clipboard_monitor import run_monitor
    asyncio.run(run_monitor(duration=duration, quiet=quiet))


# ---------------------------------------------------------------------------
# config sub-commands
# ---------------------------------------------------------------------------
config_app = typer.Typer(help="Manage configuration.")
app.add_typer(config_app, name="config")


@config_app.command("show")
def config_show(
    key: Optional[str] = typer.Argument(None, help="Specific key or None for all"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Show current configuration."""
    settings = _get_settings()
    # Serialise settings to a nested dict
    settings_dict = settings.model_dump() if hasattr(settings, "model_dump") else settings.dict()

    def _get_nested(d: dict, dotted_key: str) -> object:
        """Walk a nested dict using a dot-separated key path."""
        parts = dotted_key.split(".")
        current: object = d
        for part in parts:
            if not isinstance(current, dict) or part not in current:
                return None
            current = current[part]
        return current

    if key:
        value = _get_nested(settings_dict, key)
        if value is None:
            typer.echo(f"Key '{key}' not found.", err=True)
            raise typer.Exit(code=1)
        if json_output:
            typer.echo(json.dumps({key: value}, indent=2, default=str))
        else:
            typer.echo(f"{key} = {value}")
    else:
        if json_output:
            typer.echo(json.dumps(settings_dict, indent=2, default=str))
        else:
            def _print_flat(d: dict, prefix: str = "") -> None:
                for k, v in d.items():
                    full_key = f"{prefix}.{k}" if prefix else k
                    if isinstance(v, dict):
                        _print_flat(v, full_key)
                    else:
                        typer.echo(f"{full_key} = {v}")
            _print_flat(settings_dict)


@config_app.command("set")
def config_set(
    key: str = typer.Argument(..., help="Dotted key path (e.g. ai.backend)"),
    value: str = typer.Argument(..., help="Value"),
) -> None:
    """Set a config value and save to .env."""
    # Write KEY=VALUE into .env in the current directory (simple key=value store)
    env_path = Path(".env")
    # Read existing lines, filtering out the current key
    env_key = key.upper().replace(".", "_")
    existing_lines: list[str] = []
    if env_path.exists():
        existing_lines = [
            line for line in env_path.read_text(encoding="utf-8").splitlines()
            if not line.startswith(f"{env_key}=")
        ]
    existing_lines.append(f"{env_key}={value}")
    env_path.write_text("\n".join(existing_lines) + "\n", encoding="utf-8")
    typer.echo(f"Set {env_key}={value} in {env_path}")


# ---------------------------------------------------------------------------
# vault sub-commands
# ---------------------------------------------------------------------------
vault_app = typer.Typer(help="Manage the secure vault.")
app.add_typer(vault_app, name="vault")


@vault_app.command("setup")
def vault_setup() -> None:
    """Set up the vault with a master password (prompted securely)."""
    from copyqng.security.vault import SecureVault

    settings = _get_settings()
    vault = SecureVault(settings.security)

    if vault.is_vault_setup():
        typer.echo("Vault is already set up. Use 'vault encrypt' or 'vault decrypt'.", err=True)
        raise typer.Exit(code=1)

    password = typer.prompt("Enter master password", hide_input=True)
    confirm = typer.prompt("Confirm master password", hide_input=True)
    if password != confirm:
        typer.echo("Passwords do not match.", err=True)
        raise typer.Exit(code=1)
    vault.setup_vault(password)
    typer.echo("Vault set up successfully.")


@vault_app.command("encrypt")
def vault_encrypt(item_id: int = typer.Argument(...)) -> None:
    """Encrypt a clipboard item."""
    from copyqng.security.vault import SecureVault, VaultAuthError

    async def _run() -> None:  # type: ignore[return]
        settings = _get_settings()
        engine, clip_repo, _ = await _get_repos(settings)
        vault = SecureVault(settings.security)
        try:
            if not vault.is_vault_setup():
                typer.echo("Vault is not set up. Run 'vault setup' first.", err=True)
                raise typer.Exit(code=1)

            password = typer.prompt("Master password", hide_input=True)
            try:
                vault.unlock(password)
            except VaultAuthError as exc:
                typer.echo(str(exc), err=True)
                raise typer.Exit(code=1)

            item = await clip_repo.get_by_id(item_id)
            if item is None:
                typer.echo(f"Item {item_id} not found.", err=True)
                raise typer.Exit(code=1)
            if item.is_encrypted:
                typer.echo(f"Item {item_id} is already encrypted.")
                raise typer.Exit(code=0)

            ciphertext = vault.encrypt_item(item.content)
            item.content = ciphertext
            item.is_encrypted = True
            await clip_repo.update(item)
            vault.lock()
            typer.echo(f"Item {item_id} encrypted.")
        finally:
            await engine.dispose()

    _run_async(_run())


@vault_app.command("decrypt")
def vault_decrypt(item_id: int = typer.Argument(...)) -> None:
    """Decrypt and display a vault item."""
    from copyqng.security.vault import SecureVault, VaultAuthError

    async def _run() -> None:  # type: ignore[return]
        settings = _get_settings()
        engine, clip_repo, _ = await _get_repos(settings)
        vault = SecureVault(settings.security)
        try:
            if not vault.is_vault_setup():
                typer.echo("Vault is not set up. Run 'vault setup' first.", err=True)
                raise typer.Exit(code=1)

            password = typer.prompt("Master password", hide_input=True)
            try:
                vault.unlock(password)
            except VaultAuthError as exc:
                typer.echo(str(exc), err=True)
                raise typer.Exit(code=1)

            item = await clip_repo.get_by_id(item_id)
            if item is None:
                typer.echo(f"Item {item_id} not found.", err=True)
                raise typer.Exit(code=1)
            if not item.is_encrypted:
                typer.echo(f"Item {item_id} is not encrypted. Showing plaintext:")
                typer.echo(item.content)
                raise typer.Exit(code=0)

            plaintext = vault.decrypt_item(item.content)
            vault.lock()
            typer.echo(plaintext)
        finally:
            await engine.dispose()

    _run_async(_run())
