"""Search filter definitions and query construction helpers."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class SortField(str, Enum):
    """Fields that results may be ordered by."""
    CREATED_AT = "created_at"
    SIZE = "size"
    CONTENT = "content"
    RELEVANCE = "relevance"


class SortOrder(str, Enum):
    """Ascending or descending sort."""
    ASC = "asc"
    DESC = "desc"


# ---------------------------------------------------------------------------
# Filter dataclasses
# ---------------------------------------------------------------------------

@dataclass
class DateRangeFilter:
    """Inclusive date-range bounds.  Either or both may be ``None``."""
    start: datetime | None = None
    end: datetime | None = None


@dataclass
class SearchFilter:
    """All possible filters for a clipboard search query.

    Instances are created by the UI or the CLI and then forwarded to
    :meth:`to_whoosh_query_string` (for full-text search) or
    :meth:`to_sql_filters` (for database-level filtering).

    Attributes:
        query:            Free-text query string.
        date_range:       Inclusive time window.
        content_types:    Restrict to these ContentType string values.
        source_apps:      Restrict to items copied from these applications.
        tags:             Restrict to items carrying any of these tags.
        tab_names:        Restrict to items in these tabs.
        min_size:         Minimum content size in bytes (inclusive).
        max_size:         Maximum content size in bytes (inclusive).
        favourites_only:  Only return favourited items.
        pinned_only:      Only return pinned items.
        sort_field:       Which field to order results by.
        sort_order:       Ascending or descending.
        limit:            Page size.
        offset:           Number of results to skip (pagination).
    """
    query: str = ""
    date_range: DateRangeFilter = field(default_factory=DateRangeFilter)
    content_types: list[str] = field(default_factory=list)
    source_apps: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    tab_names: list[str] = field(default_factory=list)
    min_size: int | None = None
    max_size: int | None = None
    favourites_only: bool = False
    pinned_only: bool = False
    sort_field: SortField = SortField.CREATED_AT
    sort_order: SortOrder = SortOrder.DESC
    limit: int = 50
    offset: int = 0

    # -----------------------------------------------------------------
    # Whoosh query string
    # -----------------------------------------------------------------

    def to_whoosh_query_string(self) -> str:
        """Build a Whoosh query string from the structured filter fields.

        Only fields that are set (non-empty / non-None) contribute clauses.
        Multiple clauses are joined with ``AND``.  Each list-typed field
        (e.g. *content_types*) is internally OR-ed and wrapped in parens.

        Examples
        --------
        >>> f = SearchFilter(query="hello", content_types=["url", "code"])
        >>> f.to_whoosh_query_string()
        'hello AND content_type:(url OR code)'
        """
        clauses: list[str] = []

        if self.query.strip():
            clauses.append(self.query.strip())

        if self.content_types:
            inner: str = " OR ".join(self.content_types)
            clauses.append(f"content_type:({inner})")

        if self.source_apps:
            inner = " OR ".join(self.source_apps)
            clauses.append(f"source_app:({inner})")

        if self.tags:
            inner = " OR ".join(self.tags)
            clauses.append(f"tags:({inner})")

        if self.tab_names:
            inner = " OR ".join(self.tab_names)
            clauses.append(f"tab_name:({inner})")

        if self.date_range.start is not None:
            # Whoosh datetime range syntax: created_at:[start TO end]
            start_str: str = self.date_range.start.strftime("%Y%m%dT%H%M%S")
            end_str: str = (
                self.date_range.end.strftime("%Y%m%dT%H%M%S")
                if self.date_range.end
                else "*"
            )
            clauses.append(f"created_at:[{start_str} TO {end_str}]")
        elif self.date_range.end is not None:
            end_str = self.date_range.end.strftime("%Y%m%dT%H%M%S")
            clauses.append(f"created_at:[* TO {end_str}]")

        if self.min_size is not None and self.max_size is not None:
            clauses.append(f"size:[{self.min_size} TO {self.max_size}]")
        elif self.min_size is not None:
            clauses.append(f"size:[{self.min_size} TO *]")
        elif self.max_size is not None:
            clauses.append(f"size:[* TO {self.max_size}]")

        return " AND ".join(clauses) if clauses else "*"

    # -----------------------------------------------------------------
    # SQLAlchemy filter dict
    # -----------------------------------------------------------------

    def to_sql_filters(self) -> dict[str, Any]:
        """Convert the structured filter into a ``dict`` suitable for
        constructing SQLAlchemy ``where`` / ``filter`` clauses.

        The returned dict uses the following convention:
        * Simple equality filters are ``{column_name: value}``.
        * Range / list filters use a sub-dict with operator keys:
          ``{"$gte": ..., "$lte": ...}`` for numeric / datetime ranges and
          ``{"$in": [...]}`` for list membership.
        * Boolean flags (``favourites_only``, ``pinned_only``) are included
          only when ``True``.

        The caller is responsible for translating these into actual
        SQLAlchemy expressions against the ORM model.
        """
        filters: dict[str, Any] = {}

        if self.query.strip():
            filters["query"] = self.query.strip()

        if self.content_types:
            filters["content_type"] = {"$in": self.content_types}

        if self.source_apps:
            filters["source_app"] = {"$in": self.source_apps}

        if self.tags:
            filters["tags"] = {"$in": self.tags}

        if self.tab_names:
            filters["tab_name"] = {"$in": self.tab_names}

        # Date-range
        date_filter: dict[str, str] = {}
        if self.date_range.start is not None:
            date_filter["$gte"] = self.date_range.start.isoformat()
        if self.date_range.end is not None:
            date_filter["$lte"] = self.date_range.end.isoformat()
        if date_filter:
            filters["created_at"] = date_filter

        # Size range
        size_filter: dict[str, int] = {}
        if self.min_size is not None:
            size_filter["$gte"] = self.min_size
        if self.max_size is not None:
            size_filter["$lte"] = self.max_size
        if size_filter:
            filters["size"] = size_filter

        # Boolean flags — only include when active
        if self.favourites_only:
            filters["is_favourite"] = True
        if self.pinned_only:
            filters["is_pinned"] = True

        # Pagination / sorting
        filters["sort_field"] = self.sort_field.value
        filters["sort_order"] = self.sort_order.value
        filters["limit"] = self.limit
        filters["offset"] = self.offset

        return filters
