"""Advanced search functionality for clipboard items."""

from datetime import datetime
from typing import List, Optional

from copyqng.core.item_manager import get_item_manager
from copyqng.core.tab_manager import get_tab_manager
from copyqng.storage.models import ClipboardItem
from copyqng.storage.repositories import ItemRepository, TagRepository
from copyqng.utils.content_detection import ContentType, detect_content_types
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class SearchFilter:
    """Search filter criteria."""

    def __init__(
        self,
        query: Optional[str] = None,
        tab_name: Optional[str] = None,
        tags: Optional[List[str]] = None,
        content_type: Optional[ContentType] = None,
        source_app: Optional[str] = None,
        is_pinned: Optional[bool] = None,
        is_favorite: Optional[bool] = None,
        min_size: Optional[int] = None,
        max_size: Optional[int] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
    ) -> None:
        """Initialize search filter.

        Args:
            query: Text search query
            tab_name: Filter by tab name
            tags: Filter by tags (must have all)
            content_type: Filter by content type
            source_app: Filter by source application
            is_pinned: Filter by pinned status
            is_favorite: Filter by favorite status
            min_size: Minimum size in bytes
            max_size: Maximum size in bytes
            date_from: Filter items created after this date
            date_to: Filter items created before this date
        """
        self.query = query
        self.tab_name = tab_name
        self.tags = tags or []
        self.content_type = content_type
        self.source_app = source_app
        self.is_pinned = is_pinned
        self.is_favorite = is_favorite
        self.min_size = min_size
        self.max_size = max_size
        self.date_from = date_from
        self.date_to = date_to


class SearchEngine:
    """Advanced search engine for clipboard items."""

    def __init__(self) -> None:
        """Initialize search engine."""
        self.item_manager = get_item_manager()
        self.tab_manager = get_tab_manager()

        logger.info("search_engine_initialized")

    def search(
        self,
        filter: SearchFilter,
        limit: int = 100,
    ) -> List[ClipboardItem]:
        """Search for items matching filter criteria.

        Args:
            filter: Search filter criteria
            limit: Maximum number of results

        Returns:
            List of matching items
        """
        try:
            logger.debug(
                "search_started",
                query=filter.query,
                tab=filter.tab_name,
                limit=limit,
            )

            # Get items from item manager
            results = self.item_manager.search_items(
                query=filter.query,
                tab_name=filter.tab_name,
                tags=filter.tags,
                is_pinned=filter.is_pinned,
                is_favorite=filter.is_favorite,
                limit=limit * 2,  # Get more for filtering
            )

            # Apply additional filters
            filtered = []

            with ItemRepository() as repo:
                for item in results:
                    # Source app filter
                    if filter.source_app and item.source_app != filter.source_app:
                        continue

                    # Date filters
                    if filter.date_from and item.created_at < filter.date_from:
                        continue

                    if filter.date_to and item.created_at > filter.date_to:
                        continue

                    # Content type filter
                    if filter.content_type:
                        item_data = repo.get_item_data(item.id, "text/plain")

                        if not item_data or "text/plain" not in item_data:
                            continue

                        text = item_data["text/plain"].decode("utf-8", errors="ignore")
                        detected_types = detect_content_types(text)

                        if filter.content_type not in detected_types:
                            continue

                    # Size filters
                    if filter.min_size or filter.max_size:
                        item_data = repo.get_item_data(item.id)
                        total_size = sum(len(data) for data in item_data.values())

                        if filter.min_size and total_size < filter.min_size:
                            continue

                        if filter.max_size and total_size > filter.max_size:
                            continue

                    filtered.append(item)

                    if len(filtered) >= limit:
                        break

            logger.info("search_completed", results=len(filtered))

            return filtered

        except Exception as e:
            logger.error("search_failed", error=str(e), exc_info=True)
            return []

    def search_by_regex(self, pattern: str, limit: int = 100) -> List[ClipboardItem]:
        """Search using regular expression.

        Args:
            pattern: Regex pattern
            limit: Maximum number of results

        Returns:
            List of matching items
        """
        import re

        try:
            compiled = re.compile(pattern)
            logger.debug("regex_search_started", pattern=pattern)

            results = []

            # Get all items
            active_tab = self.tab_manager.get_active_tab()

            with ItemRepository() as repo:
                items = repo.list_by_tab(active_tab.id, limit=1000)

                for item in items:
                    item_data = repo.get_item_data(item.id, "text/plain")

                    if not item_data or "text/plain" not in item_data:
                        continue

                    text = item_data["text/plain"].decode("utf-8", errors="ignore")

                    if compiled.search(text):
                        results.append(item)

                        if len(results) >= limit:
                            break

            logger.info("regex_search_completed", results=len(results))

            return results

        except re.error as e:
            logger.error("regex_search_invalid_pattern", pattern=pattern, error=str(e))
            return []
        except Exception as e:
            logger.error("regex_search_failed", error=str(e), exc_info=True)
            return []


# Global search engine instance
_search_engine: Optional[SearchEngine] = None


def get_search_engine() -> SearchEngine:
    """Get global search engine instance.

    Returns:
        SearchEngine instance
    """
    global _search_engine
    if _search_engine is None:
        _search_engine = SearchEngine()
    return _search_engine
