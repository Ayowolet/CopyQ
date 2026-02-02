"""OCR extraction from images.  Requires pytesseract (optional dependency)."""
from __future__ import annotations

from io import BytesIO
from pathlib import Path
import structlog

logger = structlog.get_logger(__name__)


class OCRService:
    """Extracts text from images using pytesseract if available.

    The service performs an import-time availability check.  All public
    methods short-circuit and return ``None`` when pytesseract or Pillow
    is not installed, so callers never need to guard.
    """

    def __init__(self) -> None:
        self._available: bool = self._check_availability()

    # -----------------------------------------------------------------
    # Availability
    # -----------------------------------------------------------------

    @staticmethod
    def _check_availability() -> bool:
        """Return ``True`` when both *pytesseract* and *Pillow* are importable."""
        try:
            import pytesseract  # noqa: F401
            from PIL import Image  # noqa: F401
            return True
        except ImportError:
            logger.warning("pytesseract_or_pil_not_installed_ocr_disabled")
            return False

    @property
    def is_available(self) -> bool:
        """``True`` when OCR dependencies are satisfied."""
        return self._available

    # -----------------------------------------------------------------
    # File-path entry point
    # -----------------------------------------------------------------

    def extract_text(self, image_path: Path | str) -> str | None:
        """Run OCR on an image file at *image_path*.

        Args:
            image_path: Filesystem path to a supported image (PNG, JPEG, …).

        Returns:
            The extracted text with surrounding whitespace stripped, or
            ``None`` when OCR is unavailable, the file cannot be opened,
            or the result is empty.
        """
        if not self._available:
            logger.debug("ocr_extract_text_skipped_unavailable")
            return None

        import pytesseract
        from PIL import Image

        try:
            img = Image.open(str(image_path))
            text: str = pytesseract.image_to_string(img)
            stripped: str = text.strip()
            logger.debug("ocr_extract_text_success", path=str(image_path), length=len(stripped))
            return stripped if stripped else None
        except Exception:
            logger.exception("ocr_failed", path=str(image_path))
            return None

    # -----------------------------------------------------------------
    # Raw-bytes entry point
    # -----------------------------------------------------------------

    def extract_text_from_bytes(self, image_bytes: bytes, fmt: str = "PNG") -> str | None:
        """Run OCR on raw image bytes held in memory.

        Args:
            image_bytes: The raw image data.
            fmt:         The image format hint passed to Pillow
                         (e.g. ``"PNG"``, ``"JPEG"``).  Pillow will usually
                         auto-detect, but an explicit hint avoids edge cases.

        Returns:
            The extracted text with surrounding whitespace stripped, or
            ``None`` on any failure.
        """
        if not self._available:
            logger.debug("ocr_extract_text_from_bytes_skipped_unavailable")
            return None

        import pytesseract
        from PIL import Image

        try:
            buffer: BytesIO = BytesIO(image_bytes)
            img = Image.open(buffer)
            # Force-set format when Pillow can't sniff it from the stream
            if img.format is None:
                img.format = fmt.upper()
            text: str = pytesseract.image_to_string(img)
            stripped: str = text.strip()
            logger.debug(
                "ocr_extract_text_from_bytes_success",
                fmt=fmt,
                input_size=len(image_bytes),
                output_length=len(stripped),
            )
            return stripped if stripped else None
        except Exception:
            logger.exception("ocr_from_bytes_failed", fmt=fmt, input_size=len(image_bytes))
            return None
