"""Search layer — full-text index, filters, saved searches, semantic search."""

from copyqng.search.index import SearchIndex
from copyqng.search.filters import SearchFilter
from copyqng.search.saved_searches import SavedSearchManager
from copyqng.search.semantic_search import SemanticSearch

__all__ = [
    "SearchIndex",
    "SearchFilter",
    "SavedSearchManager",
    "SemanticSearch",
]
