"""Main entry point for CopyQ-NG application."""

import sys

from copyqng.cli import cli, run_repl
from copyqng.config.settings import get_settings
from copyqng.utils.logger import configure_logging, get_logger


def main() -> int:
    """Main entry point.

    Returns:
        Exit code (0 for success, non-zero for error)
    """
    # Load settings
    settings = get_settings()

    # Configure logging
    configure_logging(
        log_level=settings.log_level,
        log_format=settings.log_format,
        log_file=settings.log_file_path,
    )

    logger = get_logger(__name__)

    try:
        logger.info(
            "copyqng_starting",
            version=settings.app_version,
            debug=settings.debug,
        )

        # Check for GUI launch
        if len(sys.argv) > 1 and sys.argv[1] == "--gui":
            # Launch GUI
            from copyqng.ui.main_window import run_gui

            return run_gui()

        # Check if we should run REPL or CLI
        if len(sys.argv) == 1:
            # No arguments - run REPL
            run_repl()
            return 0
        else:
            # Run CLI command
            try:
                cli(obj={})
                return 0
            except SystemExit as e:
                return e.code if e.code else 0

    except KeyboardInterrupt:
        logger.info("copyqng_interrupted_by_user")
        return 130
    except Exception as e:
        logger.error(
            "copyqng_fatal_error",
            error=str(e),
            exc_info=True,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
