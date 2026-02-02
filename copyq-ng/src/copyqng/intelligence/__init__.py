"""Intelligence layer — classification, AI, deduplication, OCR, smart collections."""

from copyqng.intelligence.classifier import ContentClassifier
from copyqng.intelligence.ai_service import AIService
from copyqng.intelligence.deduplication import DuplicationDetector
from copyqng.intelligence.ocr import OCRService
from copyqng.intelligence.smart_collections import SmartCollectionManager

__all__ = [
    "ContentClassifier",
    "AIService",
    "DuplicationDetector",
    "OCRService",
    "SmartCollectionManager",
]
