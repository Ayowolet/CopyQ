"""Full-text search index using Whoosh."""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from whoosh import index as whoosh_index
from whoosh.fields import Schema, TEXT, ID, DATETIME, KEYWORD, NUMERIC
from whoosh.qparser import MultifieldParser
from whoosh.analysis import StandardAnalyzer
from whoosh.query import And, Or, Term
import structlog
from copyqng.app.settings import SearchSettings

logger = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

CLIPBOARD_SCHEMA: Schema = Schema(
    id=ID(stored=True, unique=True),
    content=TEXT(stored=True, analyzer=StandardAnalyzer()),
    content_type=KEYWORD(stored=True),
    source_app=KEYWORD(stored=True),
    tags=KEYWORD(stored=True),
    tab_name=KEYWORD(stored=True),
    created_at=DATETIME(stored=True),
    size=NUMERIC(stored=True),
)


# ---------------------------------------------------------------------------
# Result wrapper
# ---------------------------------------------------------------------------

class SearchResult:
    """A single hit from the search index.

    Attributes:
        item_id:    The clipboard-item primary key.
        snippet:    A short excerpt of the matched content.
        score:      Whoosh relevance score for this document.
        highlights: HTML-style highlighted excerpt produced by Whoosh.
    """

    __slots__ = ("item_id", "snippet", "score", "highlights")

    def __init__(self, item_id: int, snippet: str, score: float, highlights: str) -> None:
        self.item_id: int = item_id
        self.snippet: str = snippet
        self.score: float = score
        self.highlights: str = highlights

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"SearchResult(item_id={self.item_id}, score={self.score:.3f}, "
            f"snippet={self.snippet!r:.60})"
        )


# ---------------------------------------------------------------------------
# Index manager
# ---------------------------------------------------------------------------

class SearchIndex:
    """Manages a Whoosh index for clipboard items.

    Handles creation, incremental updates, removal, and search with
    optional content-type and tag filters.
    """

    def __init__(self, search_settings: SearchSettings) -> None:
        self._index_dir: Path = Path(search_settings.index_dir).expanduser()
        self._index: whoosh_index.FileIndex | None = None
        self._initialise_index()

    # -----------------------------------------------------------------
    # Lifecycle
    # -----------------------------------------------------------------

    def _initialise_index(self) -> None:
        """Create the index directory and Whoosh index if they do not exist,
        or open the existing index."""
        self._index_dir.mkdir(parents=True, exist_ok=True)

        if whoosh_index.exists_in(str(self._index_dir)):
            self._index = whoosh_index.open_dir(str(self._index_dir))
            logger.info("search_index_opened", path=str(self._index_dir))
        else:
            self._index = whoosh_index.create_in(str(self._index_dir), CLIPBOARD_SCHEMA)
            logger.info("search_index_created", path=str(self._index_dir))

    # -----------------------------------------------------------------
    # Mutations
    # -----------------------------------------------------------------

    def add_item(
        self,
        item_id: int,
        content: str,
        content_type: str,
        source_app: str | None,
        tags: list[str],
        tab_name: str,
        created_at: str,
        size: int,
    ) -> None:
        """Add or update a clipboard item in the index.

        Uses ``update_document`` with the ``id`` field as the unique key so
        that repeated calls for the same *item_id* overwrite rather than
        duplicate.

        Args:
            item_id:      Primary key of the clipboard item.
            content:      Full text content.
            content_type: String label (e.g. ``"url"``).
            source_app:   Source application name, or ``None``.
            tags:         List of tag strings.
            tab_name:     Name of the tab the item belongs to.
            created_at:   ISO-8601 timestamp string.
            size:         Byte-size of the content.
        """
        if self._index is None:
            logger.warning("search_index_add_item_no_index")
            return

        # Parse created_at to datetime for Whoosh's DATETIME field
        try:
            created_dt: datetime = datetime.fromisoformat(created_at)
        except (ValueError, TypeError):
            created_dt = datetime.utcnow()

        writer = self._index.writer()
        try:
            writer.update_document(
                id=str(item_id),
                content=content,
                content_type=content_type,
                source_app=source_app or "",
                tags=" ".join(tags),
                tab_name=tab_name,
                created_at=created_dt,
                size=size,
            )
            writer.commit()
            logger.debug("search_index_item_added", item_id=item_id)
        except Exception:
            writer.cancel()
            logger.exception("search_index_add_item_failed", item_id=item_id)
            raise

    def remove_item(self, item_id: int) -> None:
        """Remove a clipboard item from the index by its *item_id*.

        If the item is not present this is a no-op.
        """
        if self._index is None:
            logger.warning("search_index_remove_item_no_index")
            return

        writer = self._index.writer()
        try:
            writer.delete_by_term("id", str(item_id))
            writer.commit()
            logger.debug("search_index_item_removed", item_id=item_id)
        except Exception:
            writer.cancel()
            logger.exception("search_index_remove_item_failed", item_id=item_id)
            raise

    # -----------------------------------------------------------------
    # Search
    # -----------------------------------------------------------------

    def search(
        self,
        query: str,
        content_types: list[str] | None = None,
        tags: list[str] | None = None,
        limit: int = 50,
        use_fuzzy: bool = False,
    ) -> list[SearchResult]:
        """Full-text search with optional content-type and tag filters.

        Supports Whoosh boolean operators (``AND``, ``OR``, ``NOT``) in the
        query string.

        Args:
            query:         The user's search string.
            content_types: Restrict results to these content types.
            tags:          Restrict results to items carrying any of these tags.
            limit:         Maximum number of results.
            use_fuzzy:     Append a ``~`` wildcard to the parsed query for fuzzy
                           matching (Whoosh Term fuzzy).

        Returns:
            List of :class:`SearchResult` sorted by Whoosh relevance.
        """
        if self._index is None:
            logger.warning("search_index_search_no_index")
            return []

        if not query.strip():
            return []

        with self._index.searcher() as searcher:
            # Parse the free-text query across content, source_app, and tags
            parser = MultifieldParser(
                ["content", "source_app", "tags"],
                schema=self._index.schema,
            )
            parsed_query = parser.parse(query)

            # Apply fuzzy expansion when requested
            if use_fuzzy:
                # Wrap in a fuzzy term by appending ~ to raw query and re-parsing
                fuzzy_parser = MultifieldParser(
                    ["content"],
                    schema=self._index.schema,
                )
                parsed_query = fuzzy_parser.parse(query + "~")

            # Build filter clauses
            filter_clauses: list[object] = [parsed_query]

            if content_types:
                type_terms = [Term("content_type", ct) for ct in content_types]
                filter_clauses.append(Or(type_terms))

            if tags:
                tag_terms = [Term("tags", t) for t in tags]
                filter_clauses.append(Or(tag_terms))

            # Combine all clauses with AND
            if len(filter_clauses) == 1:
                final_query = filter_clauses[0]
            else:
                final_query = And(filter_clauses)

            results = searcher.search(final_query, limit=limit)

            search_results: list[SearchResult] = []
            for hit in results:
                content_text: str = hit["content"]
                # Generate a short snippet (first 120 chars)
                snippet: str = content_text[:120].replace("\n", " ").strip()
                if len(content_text) > 120:
                    snippet += "…"

                # Request highlighted excerpt from Whoosh
                try:
                    highlights_html: str = hit.highlights("content", limit=1)
                except Exception:
                    highlights_html = snippet

                search_results.append(
                    SearchResult(
                        item_id=int(hit["id"]),
                        snippet=snippet,
                        score=hit.score,
                        highlights=highlights_html,
                    )
                )

            logger.debug(
                "search_executed",
                query=query,
                hit_count=len(search_results),
                content_type_filter=content_types,
                tag_filter=tags,
            )
            return search_results

    # -----------------------------------------------------------------
    # Stats / lifecycle
    # -----------------------------------------------------------------

    def get_stats(self) -> dict[str, int]:
        """Return basic index statistics.

        Returns:
            ``{"doc_count": <int>}`` where *doc_count* is the number of
            documents currently in the index.
        """
        if self._index is None:
            return {"doc_count": 0}

        with self._index.searcher() as searcher:
            return {"doc_count": searcher.doc_count()}

    def close(self) -> None:
        """Close the underlying Whoosh index.  Safe to call multiple times."""
        if self._index is not None:
            self._index.close()
            self._index = None
            logger.debug("search_index_closed")
