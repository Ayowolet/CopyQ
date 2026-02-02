"""Semantic (embedding-based) search.  Requires sentence-transformers."""
from __future__ import annotations

import numpy as np
import structlog

logger = structlog.get_logger(__name__)


class SemanticSearch:
    """Similarity search over clipboard items using sentence-transformer embeddings.

    The class is designed to degrade gracefully: if ``sentence-transformers``
    is not installed every public method is a no-op and :attr:`is_available`
    returns ``False``.

    Attributes:
        _model_name:   Hugging-Face model identifier (default ``all-MiniLM-L6-v2``).
        _model:        The loaded ``SentenceTransformer`` instance (or ``None``).
        _embeddings:   In-memory store mapping ``item_id`` to its embedding vector.
        _available:    ``True`` when the dependency is importable.
    """

    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self._model_name: str = model_name
        self._model: object | None = None  # SentenceTransformer instance after initialise()
        self._embeddings: dict[int, list[float]] = {}
        self._available: bool = self._check_availability()

    # -----------------------------------------------------------------
    # Availability
    # -----------------------------------------------------------------

    @staticmethod
    def _check_availability() -> bool:
        """Probe for the ``sentence_transformers`` package at import time."""
        try:
            from sentence_transformers import SentenceTransformer  # noqa: F401
            return True
        except ImportError:
            logger.warning("sentence_transformers_not_installed_semantic_search_disabled")
            return False

    @property
    def is_available(self) -> bool:
        """``True`` when the sentence-transformers package is installed."""
        return self._available

    # -----------------------------------------------------------------
    # Lifecycle
    # -----------------------------------------------------------------

    def initialise(self) -> None:
        """Load the sentence-transformer model into memory.

        This is an intentionally blocking call; it should be invoked once
        during application startup (or lazily on first use if preferred).
        Does nothing when the dependency is missing.
        """
        if not self._available:
            logger.debug("semantic_search_initialise_skipped_unavailable")
            return

        from sentence_transformers import SentenceTransformer  # type: ignore[import]

        self._model = SentenceTransformer(self._model_name)
        logger.info("semantic_search_model_loaded", model=self._model_name)

    # -----------------------------------------------------------------
    # Embedding management
    # -----------------------------------------------------------------

    def add_or_update(self, item_id: int, content: str) -> None:
        """Compute and store the embedding vector for *item_id*.

        If an embedding already exists for this id it is overwritten.
        Silently returns when the model has not been initialised or the
        dependency is missing.

        Args:
            item_id:  Clipboard item primary key.
            content:  The text to encode.
        """
        if not self._available or self._model is None:
            logger.debug("semantic_search_add_or_update_skipped", item_id=item_id)
            return

        try:
            # sentence-transformers encode() accepts a list and returns a 2-D numpy array
            embedding_array: np.ndarray = self._model.encode([content])  # type: ignore[union-attr]
            self._embeddings[item_id] = embedding_array[0].tolist()
            logger.debug("semantic_search_embedding_stored", item_id=item_id, dim=len(self._embeddings[item_id]))
        except Exception:
            logger.warning("semantic_search_add_or_update_failed", item_id=item_id, exc_info=True)

    def remove(self, item_id: int) -> None:
        """Delete the stored embedding for *item_id*.

        No-op when the id is not present.
        """
        if item_id in self._embeddings:
            del self._embeddings[item_id]
            logger.debug("semantic_search_embedding_removed", item_id=item_id)

    # -----------------------------------------------------------------
    # Query
    # -----------------------------------------------------------------

    def search(self, query: str, top_k: int = 10) -> list[tuple[int, float]]:
        """Find the *top_k* most similar items to *query*.

        Args:
            query: The user's search string.
            top_k: Number of results to return.

        Returns:
            A list of ``(item_id, similarity_score)`` tuples sorted by
            descending similarity.  Returns an empty list when the model is
            not loaded or no embeddings have been stored.
        """
        if not self._available or self._model is None or not self._embeddings:
            logger.debug("semantic_search_query_skipped", reason="model_or_embeddings_missing")
            return []

        try:
            # Encode the query
            query_embedding_array: np.ndarray = self._model.encode([query])  # type: ignore[union-attr]
            query_vec: list[float] = query_embedding_array[0].tolist()

            # Score every stored embedding
            scored: list[tuple[int, float]] = []
            for item_id, item_vec in self._embeddings.items():
                similarity: float = self._cosine_similarity(query_vec, item_vec)
                scored.append((item_id, similarity))

            # Sort descending by similarity and truncate
            scored.sort(key=lambda pair: pair[1], reverse=True)
            results: list[tuple[int, float]] = scored[:top_k]

            logger.debug(
                "semantic_search_results",
                query=query[:80],
                result_count=len(results),
                top_score=results[0][1] if results else 0.0,
            )
            return results
        except Exception:
            logger.warning("semantic_search_query_failed", exc_info=True)
            return []

    # -----------------------------------------------------------------
    # Math helpers
    # -----------------------------------------------------------------

    @staticmethod
    def _cosine_similarity(a: list[float], b: list[float]) -> float:
        """Compute cosine similarity between two vectors.

        Returns 0.0 when either vector is all-zeros to avoid division by zero.

        Args:
            a: First vector.
            b: Second vector (must be the same length as *a*).

        Returns:
            A float in the range [-1.0, 1.0].
        """
        a_arr: np.ndarray = np.array(a, dtype=np.float64)
        b_arr: np.ndarray = np.array(b, dtype=np.float64)

        dot_product: float = float(np.dot(a_arr, b_arr))
        norm_a: float = float(np.linalg.norm(a_arr))
        norm_b: float = float(np.linalg.norm(b_arr))

        if norm_a == 0.0 or norm_b == 0.0:
            return 0.0

        return dot_product / (norm_a * norm_b)
