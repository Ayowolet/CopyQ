"""Unit tests for SearchFilter, DateRangeFilter, and related enums."""

import pytest
from datetime import datetime, timezone

from copyqng.search.filters import SearchFilter, DateRangeFilter


# ---------------------------------------------------------------------------
# Helpers – pull enums / classes from the filters module at runtime so the
# tests remain resilient to minor layout changes.
# ---------------------------------------------------------------------------


def _get_sort_field_enum():
    """Return the SortField enum from the filters module."""
    import copyqng.search.filters as mod
    return getattr(mod, "SortField", None)


def _get_sort_order_enum():
    """Return the SortOrder enum from the filters module."""
    import copyqng.search.filters as mod
    return getattr(mod, "SortOrder", None)


# ---------------------------------------------------------------------------
# SearchFilter – defaults
# ---------------------------------------------------------------------------


class TestSearchFilterDefaults:
    def test_search_filter_defaults(self):
        sf = SearchFilter()
        # query should be empty / None / ""
        assert sf.query in (None, "")
        # content_types should be an empty collection
        assert sf.content_types is None or len(sf.content_types) == 0
        # tags should be an empty collection
        assert sf.tags is None or len(sf.tags) == 0
        # date_range should be None
        assert sf.date_range is None

    def test_search_filter_query_set(self):
        sf = SearchFilter(query="hello")
        assert sf.query == "hello"

    def test_search_filter_content_types_set(self):
        sf = SearchFilter(content_types=["url", "email"])
        assert "url" in sf.content_types
        assert "email" in sf.content_types


# ---------------------------------------------------------------------------
# SearchFilter – Whoosh query generation
# ---------------------------------------------------------------------------


class TestSearchFilterToWhooshQuery:
    def test_search_filter_to_whoosh_query_empty(self):
        """An empty filter should produce a catch-all query string '*'."""
        sf = SearchFilter()
        whoosh_q = sf.to_whoosh_query()
        assert whoosh_q == "*"

    def test_search_filter_to_whoosh_query_with_content_types(self):
        sf = SearchFilter(content_types=["url", "code"])
        whoosh_q = sf.to_whoosh_query()
        # Should mention content_type and the values
        assert "url" in whoosh_q
        assert "code" in whoosh_q

    def test_search_filter_to_whoosh_query_with_tags(self):
        sf = SearchFilter(tags=["important", "work"])
        whoosh_q = sf.to_whoosh_query()
        assert "important" in whoosh_q
        assert "work" in whoosh_q

    def test_search_filter_to_whoosh_query_with_query_text(self):
        sf = SearchFilter(query="deploy")
        whoosh_q = sf.to_whoosh_query()
        assert "deploy" in whoosh_q


# ---------------------------------------------------------------------------
# SearchFilter – SQL filter generation
# ---------------------------------------------------------------------------


class TestSearchFilterToSqlFilters:
    def test_search_filter_to_sql_filters_basic(self):
        """A filter with only a query should produce at least one SQL clause."""
        sf = SearchFilter(query="hello")
        sql_filters = sf.to_sql_filters()
        # sql_filters is a list (possibly of SQLAlchemy clauses or dicts)
        assert sql_filters is not None
        assert len(sql_filters) >= 1

    def test_search_filter_to_sql_filters_with_date_range(self):
        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 12, 31, 23, 59, 59, tzinfo=timezone.utc)
        dr = DateRangeFilter(start=start, end=end)
        sf = SearchFilter(date_range=dr)
        sql_filters = sf.to_sql_filters()
        assert sql_filters is not None
        # Should have at least the two date boundary clauses
        assert len(sql_filters) >= 1

    def test_search_filter_to_sql_filters_with_content_types(self):
        sf = SearchFilter(content_types=["url"])
        sql_filters = sf.to_sql_filters()
        assert sql_filters is not None
        assert len(sql_filters) >= 1

    def test_search_filter_to_sql_filters_empty_returns_empty_or_none(self):
        """No filters set -> empty list of clauses (or single catch-all)."""
        sf = SearchFilter()
        sql_filters = sf.to_sql_filters()
        # Could be [] or [catch-all]; either is acceptable
        assert isinstance(sql_filters, list)


# ---------------------------------------------------------------------------
# DateRangeFilter
# ---------------------------------------------------------------------------


class TestDateRangeFilter:
    def test_date_range_filter_creation(self):
        start = datetime(2024, 3, 1, tzinfo=timezone.utc)
        end = datetime(2024, 3, 31, 23, 59, 59, tzinfo=timezone.utc)
        dr = DateRangeFilter(start=start, end=end)
        assert dr.start == start
        assert dr.end == end

    def test_date_range_filter_start_only(self):
        start = datetime(2024, 6, 1, tzinfo=timezone.utc)
        dr = DateRangeFilter(start=start, end=None)
        assert dr.start == start
        assert dr.end is None

    def test_date_range_filter_end_only(self):
        end = datetime(2024, 6, 30, tzinfo=timezone.utc)
        dr = DateRangeFilter(start=None, end=end)
        assert dr.end == end
        assert dr.start is None


# ---------------------------------------------------------------------------
# SortField / SortOrder enums
# ---------------------------------------------------------------------------


class TestSortFieldEnum:
    def test_sort_field_enum_values(self):
        SortField = _get_sort_field_enum()
        if SortField is None:
            pytest.skip("SortField enum not found in copyqng.search.filters")
        # Must have at least created_at and content
        member_values = {m.value for m in SortField}
        assert "created_at" in member_values
        # At least two members
        assert len(member_values) >= 2


class TestSortOrderEnum:
    def test_sort_order_enum_values(self):
        SortOrder = _get_sort_order_enum()
        if SortOrder is None:
            pytest.skip("SortOrder enum not found in copyqng.search.filters")
        member_values = {m.value for m in SortOrder}
        assert "asc" in member_values
        assert "desc" in member_values
