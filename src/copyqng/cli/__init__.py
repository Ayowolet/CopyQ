"""Command-line interface for CopyQ-NG."""

from copyqng.cli.commands import cli
from copyqng.cli.repl import run_repl

__all__ = ["cli", "run_repl"]
