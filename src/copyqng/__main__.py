"""Main entry point for CopyQ-NG application."""

import sys
from pathlib import Path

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

        # TODO: Launch GUI or CLI based on arguments
        print(f"CopyQ-NG v{settings.app_version}")
        print("Sprint 1 - Foundation Complete!")
        print()
        print("Configuration:")
        print(f"  Database: {settings.get_database_path()}")
        print(f"  Data Directory: {settings.get_external_data_path()}")
        print(f"  Config Directory: {settings.get_config_dir()}")
        print(f"  Max Items: {settings.max_items}")
        print(f"  Theme: {settings.theme}")
        print(f"  Log Level: {settings.log_level}")
        print()
        print("Status:")
        print("  ✓ Configuration system working")
        print("  ✓ Logging infrastructure ready")
        print("  ✓ Dependencies installed")
        print()
        print("Next: Implement Phase 2 (Data Storage Layer)")

        logger.info("copyqng_initialization_complete")
        return 0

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
