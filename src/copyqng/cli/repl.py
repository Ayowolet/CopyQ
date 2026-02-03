"""Interactive REPL for CopyQ-NG.

Provides an interactive shell with command history, autocomplete, and colored output.
"""

import cmd
import readline
import sys
from typing import List, Optional

import click

from copyqng.cli.commands import cli
from copyqng.config.settings import get_settings
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class CopyQNGRepl(cmd.Cmd):
    """Interactive REPL for CopyQ-NG."""

    intro = """
╔═══════════════════════════════════════════════════════════════╗
║                    CopyQ-NG Interactive Shell                  ║
╚═══════════════════════════════════════════════════════════════╝

Type 'help' or '?' to list commands.
Type 'exit' or 'quit' to exit.
Type 'help <command>' for help on a specific command.
"""

    prompt = "copyqng> "

    def __init__(self) -> None:
        """Initialize REPL."""
        super().__init__()
        self.settings = get_settings()

        # Configure readline for history and autocomplete
        self._setup_readline()

    def _setup_readline(self) -> None:
        """Configure readline for better UX."""
        try:
            # History file
            history_file = self.settings.get_config_dir() / "repl_history"
            history_file.parent.mkdir(parents=True, exist_ok=True)

            try:
                readline.read_history_file(str(history_file))
            except FileNotFoundError:
                pass

            # Save history on exit
            import atexit

            atexit.register(readline.write_history_file, str(history_file))

            # Set history length
            readline.set_history_length(1000)

        except Exception as e:
            logger.warning("readline_setup_failed", error=str(e))

    def emptyline(self) -> bool:
        """Handle empty line (do nothing)."""
        return False

    def do_add(self, arg: str) -> None:
        """Add text to clipboard history.
        Usage: add <text>
        """
        self._run_cli_command(["add"] + self._parse_args(arg))

    def do_read(self, arg: str) -> None:
        """Read item at index.
        Usage: read <index> [--tab <name>]
        """
        self._run_cli_command(["read"] + self._parse_args(arg))

    def do_list(self, arg: str) -> None:
        """List items in clipboard history.
        Usage: list [tab_name] [--limit <n>]
        """
        self._run_cli_command(["list"] + self._parse_args(arg))

    def do_tab(self, arg: str) -> None:
        """Get or set active tab.
        Usage: tab [name]
        """
        self._run_cli_command(["tab"] + self._parse_args(arg))

    def do_search(self, arg: str) -> None:
        """Search clipboard history.
        Usage: search <query> [--tab <name>] [--limit <n>]
        """
        self._run_cli_command(["search"] + self._parse_args(arg))

    def do_clipboard(self, arg: str) -> None:
        """Get current clipboard content.
        Usage: clipboard
        """
        self._run_cli_command(["clipboard"])

    def do_copy(self, arg: str) -> None:
        """Set clipboard content.
        Usage: copy <text>
        """
        self._run_cli_command(["copy"] + self._parse_args(arg))

    def do_import(self, arg: str) -> None:
        """Import from CopyQ JSON.
        Usage: import <file>
        """
        self._run_cli_command(["import"] + self._parse_args(arg))

    def do_export(self, arg: str) -> None:
        """Export to JSON file.
        Usage: export <file> [--tab <name>]
        """
        self._run_cli_command(["export"] + self._parse_args(arg))

    def do_config(self, arg: str) -> None:
        """Get or set configuration.
        Usage: config [key] [value]
        """
        self._run_cli_command(["config"] + self._parse_args(arg))

    def do_clear(self, arg: str) -> None:
        """Clear the screen.
        Usage: clear
        """
        click.clear()

    def do_version(self, arg: str) -> None:
        """Show version information.
        Usage: version
        """
        click.echo(f"CopyQ-NG v{self.settings.app_version}")

    def do_exit(self, arg: str) -> bool:
        """Exit the REPL.
        Usage: exit
        """
        click.echo("Goodbye!")
        return True

    def do_quit(self, arg: str) -> bool:
        """Exit the REPL (alias for exit).
        Usage: quit
        """
        return self.do_exit(arg)

    def do_EOF(self, arg: str) -> bool:
        """Handle Ctrl+D."""
        click.echo()  # New line
        return self.do_exit(arg)

    def completedefault(self, text: str, line: str, begidx: int, endidx: int) -> List[str]:
        """Tab completion for commands."""
        # Get list of available commands
        commands = [name[3:] for name in dir(self) if name.startswith("do_")]

        # Filter by prefix
        if not text:
            return commands
        else:
            return [cmd for cmd in commands if cmd.startswith(text)]

    def _parse_args(self, arg: str) -> List[str]:
        """Parse command arguments."""
        import shlex

        try:
            return shlex.split(arg)
        except ValueError:
            # If parsing fails, split by spaces
            return arg.split()

    def _run_cli_command(self, args: List[str]) -> None:
        """Run a CLI command and handle errors."""
        try:
            # Create a context with json_output=False for REPL
            ctx = click.Context(cli, obj={"json_output": False})
            cli.invoke(ctx, args=args)
        except click.ClickException as e:
            e.show()
        except SystemExit:
            # Ignore sys.exit() from CLI commands
            pass
        except Exception as e:
            click.echo(f"Error: {e}", err=True)
            logger.error("repl_command_failed", command=args, error=str(e), exc_info=True)


def run_repl() -> None:
    """Run the interactive REPL."""
    try:
        repl = CopyQNGRepl()
        repl.cmdloop()
    except KeyboardInterrupt:
        click.echo("\nGoodbye!")
    except Exception as e:
        logger.error("repl_fatal_error", error=str(e), exc_info=True)
        click.echo(f"Fatal error: {e}", err=True)
        sys.exit(1)


if __name__ == "__main__":
    run_repl()
