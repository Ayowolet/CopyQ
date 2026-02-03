"""Clipboard monitoring with cross-platform support.

This module provides clipboard monitoring functionality:
- Polling-based change detection
- Multiple MIME type support
- Platform-specific enhancements (macOS, Linux, Windows)
- Async monitoring with configurable interval
- Event emission on clipboard changes
"""

import asyncio
import hashlib
import sys
from datetime import datetime
from typing import Callable, Dict, Optional

import pyperclip

from copyqng.config.settings import get_settings
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)

# Platform-specific imports
_platform = sys.platform
_has_appkit = False

if _platform == "darwin":
    try:
        from AppKit import NSPasteboard, NSPasteboardTypeString, NSStringPboardType
        _has_appkit = True
    except ImportError:
        logger.warning("appkit_not_available_using_pyperclip")


class ClipboardMonitor:
    """Monitor clipboard for changes and emit events."""

    def __init__(
        self,
        on_change: Optional[Callable[[Dict[str, bytes], Dict[str, str]], None]] = None,
        check_interval_ms: Optional[int] = None,
    ) -> None:
        """Initialize clipboard monitor.

        Args:
            on_change: Callback function(data, metadata) called on clipboard change
            check_interval_ms: Polling interval in milliseconds (from settings if None)
        """
        self.settings = get_settings()
        self.on_change = on_change
        self.check_interval_ms = check_interval_ms or self.settings.clipboard_check_interval_ms

        self._monitoring = False
        self._last_hash: Optional[str] = None
        self._monitor_task: Optional[asyncio.Task] = None

        logger.info(
            "clipboard_monitor_initialized",
            platform=_platform,
            appkit_available=_has_appkit,
            interval_ms=self.check_interval_ms,
        )

    def start(self) -> None:
        """Start monitoring clipboard."""
        if self._monitoring:
            logger.warning("clipboard_monitor_already_running")
            return

        self._monitoring = True
        logger.info("clipboard_monitor_started")

        # Initialize with current clipboard state
        try:
            data, _ = self.get_clipboard_data()
            self._last_hash = self._calculate_hash(data)
        except Exception as e:
            logger.error("clipboard_monitor_init_failed", error=str(e))

    def stop(self) -> None:
        """Stop monitoring clipboard."""
        if not self._monitoring:
            return

        self._monitoring = False

        if self._monitor_task:
            self._monitor_task.cancel()
            self._monitor_task = None

        logger.info("clipboard_monitor_stopped")

    async def start_async(self) -> None:
        """Start async monitoring loop."""
        if self._monitor_task:
            logger.warning("clipboard_monitor_task_already_running")
            return

        self._monitoring = True
        self._monitor_task = asyncio.create_task(self._monitor_loop())
        logger.info("clipboard_monitor_async_started")

    async def _monitor_loop(self) -> None:
        """Async monitoring loop."""
        interval_seconds = self.check_interval_ms / 1000.0

        while self._monitoring:
            try:
                self.check_clipboard()
                await asyncio.sleep(interval_seconds)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("clipboard_monitor_error", error=str(e), exc_info=True)
                await asyncio.sleep(interval_seconds)

        logger.info("clipboard_monitor_loop_ended")

    def check_clipboard(self) -> bool:
        """Check clipboard for changes.

        Returns:
            True if clipboard changed, False otherwise
        """
        if not self._monitoring:
            return False

        try:
            data, metadata = self.get_clipboard_data()

            if not data:
                return False

            current_hash = self._calculate_hash(data)

            if current_hash != self._last_hash:
                self._last_hash = current_hash
                logger.debug("clipboard_changed", hash=current_hash[:8])

                if self.on_change:
                    self.on_change(data, metadata)

                return True

            return False

        except Exception as e:
            logger.error("clipboard_check_failed", error=str(e))
            return False

    def get_clipboard_data(self) -> tuple[Dict[str, bytes], Dict[str, str]]:
        """Get clipboard data with all available MIME types.

        Returns:
            Tuple of (data dict, metadata dict)
            data: {mime_type: content_bytes}
            metadata: {key: value} (source_app, etc.)
        """
        data: Dict[str, bytes] = {}
        metadata: Dict[str, str] = {}

        if _has_appkit and _platform == "darwin":
            # Use macOS NSPasteboard for better MIME type detection
            data, metadata = self._get_macos_clipboard()
        else:
            # Fall back to pyperclip (text only)
            data = self._get_basic_clipboard()

        return data, metadata

    def has_clipboard_changed(self) -> bool:
        """Check if clipboard has changed since last check.

        Returns:
            True if changed, False otherwise
        """
        data, _ = self.get_clipboard_data()
        current_hash = self._calculate_hash(data)

        if current_hash != self._last_hash:
            self._last_hash = current_hash
            return True

        return False

    def _get_basic_clipboard(self) -> Dict[str, bytes]:
        """Get basic clipboard content using pyperclip.

        Returns:
            Dictionary with text/plain content
        """
        try:
            text = pyperclip.paste()
            if text:
                return {"text/plain": text.encode("utf-8")}
        except Exception as e:
            logger.error("clipboard_read_failed", error=str(e))

        return {}

    def _get_macos_clipboard(self) -> tuple[Dict[str, bytes], Dict[str, str]]:
        """Get clipboard content from macOS NSPasteboard.

        Returns:
            Tuple of (data dict, metadata dict)
        """
        data: Dict[str, bytes] = {}
        metadata: Dict[str, str] = {}

        try:
            pasteboard = NSPasteboard.generalPasteboard()
            types = pasteboard.types()

            if not types:
                return data, metadata

            # Get text/plain if available
            if NSPasteboardTypeString in types or NSStringPboardType in types:
                text = pasteboard.stringForType_(NSPasteboardTypeString)
                if text:
                    data["text/plain"] = text.encode("utf-8")

            # Get HTML if available
            if "public.html" in types:
                html_data = pasteboard.dataForType_("public.html")
                if html_data:
                    data["text/html"] = bytes(html_data)

            # Get RTF if available
            if "public.rtf" in types:
                rtf_data = pasteboard.dataForType_("public.rtf")
                if rtf_data:
                    data["text/rtf"] = bytes(rtf_data)

            # Get image data if available
            image_types = ["public.png", "public.jpeg", "public.tiff"]
            for img_type in image_types:
                if img_type in types:
                    img_data = pasteboard.dataForType_(img_type)
                    if img_data:
                        mime_type = f"image/{img_type.split('.')[-1]}"
                        data[mime_type] = bytes(img_data)
                        break

            # Try to get source application (may not always be available)
            # This is platform-specific and may not work in all cases
            try:
                from AppKit import NSWorkspace

                active_app = NSWorkspace.sharedWorkspace().activeApplication()
                if active_app:
                    metadata["source_app"] = active_app.get("NSApplicationName", "")
            except Exception:
                pass

        except Exception as e:
            logger.error("macos_clipboard_read_failed", error=str(e))
            # Fallback to basic clipboard
            return self._get_basic_clipboard(), metadata

        return data, metadata

    def set_clipboard_data(self, data: Dict[str, bytes]) -> bool:
        """Set clipboard content.

        Args:
            data: Dictionary of MIME type to content

        Returns:
            True if successful, False otherwise
        """
        if not data:
            return False

        try:
            if _has_appkit and _platform == "darwin":
                return self._set_macos_clipboard(data)
            else:
                return self._set_basic_clipboard(data)
        except Exception as e:
            logger.error("clipboard_write_failed", error=str(e))
            return False

    def _set_basic_clipboard(self, data: Dict[str, bytes]) -> bool:
        """Set basic clipboard content using pyperclip.

        Args:
            data: Data dictionary

        Returns:
            True if successful
        """
        # Get text/plain if available
        text_data = data.get("text/plain")
        if text_data:
            text = text_data.decode("utf-8") if isinstance(text_data, bytes) else text_data
            pyperclip.copy(text)
            return True

        return False

    def _set_macos_clipboard(self, data: Dict[str, bytes]) -> bool:
        """Set clipboard content on macOS NSPasteboard.

        Args:
            data: Data dictionary

        Returns:
            True if successful
        """
        try:
            pasteboard = NSPasteboard.generalPasteboard()
            pasteboard.clearContents()

            # Set text/plain
            if "text/plain" in data:
                text = data["text/plain"].decode("utf-8")
                pasteboard.setString_forType_(text, NSPasteboardTypeString)

            # Set HTML
            if "text/html" in data:
                from AppKit import NSData

                html_data = NSData.dataWithBytes_length_(data["text/html"], len(data["text/html"]))
                pasteboard.setData_forType_(html_data, "public.html")

            # Set RTF
            if "text/rtf" in data:
                from AppKit import NSData

                rtf_data = NSData.dataWithBytes_length_(data["text/rtf"], len(data["text/rtf"]))
                pasteboard.setData_forType_(rtf_data, "public.rtf")

            # Set image data
            for mime_type in ["image/png", "image/jpeg", "image/tiff"]:
                if mime_type in data:
                    from AppKit import NSData

                    img_data = data[mime_type]
                    ns_data = NSData.dataWithBytes_length_(img_data, len(img_data))
                    pasteboard_type = f"public.{mime_type.split('/')[-1]}"
                    pasteboard.setData_forType_(ns_data, pasteboard_type)
                    break

            return True

        except Exception as e:
            logger.error("macos_clipboard_write_failed", error=str(e))
            return False

    def _calculate_hash(self, data: Dict[str, bytes]) -> str:
        """Calculate hash of clipboard data for change detection.

        Args:
            data: Clipboard data dictionary

        Returns:
            SHA256 hash string
        """
        if not data:
            return ""

        # Use text/plain for hashing if available
        content = data.get("text/plain", b"")
        if not content:
            # Use first available content
            content = next(iter(data.values()), b"")

        return hashlib.sha256(content).hexdigest()

    @property
    def is_monitoring(self) -> bool:
        """Check if monitoring is active.

        Returns:
            True if monitoring, False otherwise
        """
        return self._monitoring


def create_monitor(
    on_change: Optional[Callable[[Dict[str, bytes], Dict[str, str]], None]] = None,
) -> ClipboardMonitor:
    """Create a clipboard monitor instance.

    Args:
        on_change: Callback function for clipboard changes

    Returns:
        ClipboardMonitor instance

    Example:
        >>> def handle_change(data, metadata):
        ...     print(f"Clipboard changed: {len(data)} MIME types")
        >>> monitor = create_monitor(on_change=handle_change)
        >>> monitor.start()
    """
    return ClipboardMonitor(on_change=on_change)
