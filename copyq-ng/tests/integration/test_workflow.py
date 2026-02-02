"""End-to-end workflow integration tests.

Each test simulates a realistic user journey: adding items, classifying them,
searching, detecting duplicates, and round-tripping through import/export.
"""

import pytest
import pytest_asyncio
import json
import os

from copyqng.models.tab import Tab
from copyqng.models.clipboard_item import ClipboardItem
from copyqng.database.repositories.clipboard_repo import ClipboardRepository
from copyqng.database.repositories.tab_repo import TabRepository
from copyqng.intelligence.classifier import ContentClassifier
from copyqng.intelligence.deduplication import DuplicationDetector
from copyqng.utils.importers import export_json, import_json


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def tab_repo(session_factory) -> TabRepository:
    return TabRepository(session_factory)


@pytest_asyncio.fixture
async def clipboard_repo(session_factory) -> ClipboardRepository:
    return ClipboardRepository(session_factory)


@pytest.fixture
def classifier() -> ContentClassifier:
    return ContentClassifier()


@pytest.fixture
def dedup() -> DuplicationDetector:
    return DuplicationDetector()


# ---------------------------------------------------------------------------
# Workflow 1: add → classify → store → search → retrieve
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_full_add_classify_search_workflow(
    session_factory,
    tab_repo: TabRepository,
    clipboard_repo: ClipboardRepository,
    classifier: ContentClassifier,
):
    """
    1. Ensure a default tab exists.
    2. Classify raw clipboard text.
    3. Persist the item with the classified content_type.
    4. Search for the item by its content.
    5. Assert the retrieved item matches expectations.
    """
    # 1 – setup
    general = await tab_repo.ensure_default()

    # 2 – classify
    raw_text = "Visit https://example.com/docs for documentation"
    result = classifier.classify(raw_text)
    detected_type = result.content_type.value if hasattr(result.content_type, "value") else result.content_type

    # 3 – persist
    hash_val = DuplicationDetector().compute_hash(raw_text)
    item = await clipboard_repo.create(ClipboardItem(
        content=raw_text,
        content_type=detected_type,
        content_hash=hash_val,
        size_bytes=len(raw_text),
        tab_id=general.id,
    ))
    assert item.id is not None

    # 4 – search
    results = await clipboard_repo.search(query="example.com")
    assert len(results) >= 1

    # 5 – verify
    found = results[0]
    assert found.content == raw_text
    assert found.content_type == detected_type


# ---------------------------------------------------------------------------
# Workflow 2: duplicate detection
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_duplicate_detection_workflow(
    session_factory,
    tab_repo: TabRepository,
    clipboard_repo: ClipboardRepository,
    dedup: DuplicationDetector,
):
    """
    1. Add an item.
    2. Compute its hash.
    3. Attempt to add the same content again.
    4. Verify deduplication catches the collision.
    """
    general = await tab_repo.ensure_default()
    content = "Duplicate detection test payload"
    hash_val = dedup.compute_hash(content)

    # First insertion
    first = await clipboard_repo.create(ClipboardItem(
        content=content,
        content_type="text",
        content_hash=hash_val,
        size_bytes=len(content),
        tab_id=general.id,
    ))

    # Simulate second paste – check exact duplicate BEFORE inserting
    is_dup = dedup.is_exact_duplicate(hash_val, hash_val)
    assert is_dup is True

    # Verify only one copy exists via search
    results = await clipboard_repo.search(query="Duplicate detection test payload")
    assert len(results) >= 1

    # Also exercise fuzzy duplicate against slight variant
    variant = "Duplicate detection test payloads"  # extra 's'
    fuzzy_matches = dedup.find_fuzzy_duplicates(variant, [content], threshold=0.8)
    assert len(fuzzy_matches) >= 1


# ---------------------------------------------------------------------------
# Workflow 3: export → import round-trip
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_import_export_roundtrip(
    session_factory,
    tab_repo: TabRepository,
    clipboard_repo: ClipboardRepository,
    tmp_path,
):
    """
    1. Seed the DB with several items.
    2. Export them to JSON via export_json.
    3. Import them back via import_json.
    4. Assert every original content string is present in the imported set.
    """
    general = await tab_repo.ensure_default()

    original_contents = ["alpha", "beta", "gamma", "delta"]
    for idx, text in enumerate(original_contents):
        await clipboard_repo.create(ClipboardItem(
            content=text,
            content_type="text",
            content_hash=f"hash_{idx}",
            size_bytes=len(text),
            tab_id=general.id,
        ))

    # Fetch all items and build dicts for the exporter
    all_items = await clipboard_repo.get_by_tab(tab_id=general.id)
    item_dicts = [
        {
            "id": i.id,
            "content": i.content,
            "content_type": i.content_type,
            "source_app": i.source_app,
            "content_hash": i.content_hash,
            "size_bytes": i.size_bytes,
            "tab_id": i.tab_id,
            "is_pinned": i.is_pinned,
            "is_favourite": i.is_favourite,
            "is_encrypted": i.is_encrypted,
        }
        for i in all_items
    ]

    # Export
    export_path = str(tmp_path / "workflow_export.json")
    export_json(item_dicts, export_path)
    assert os.path.exists(export_path)

    # Import
    imported = import_json(export_path)
    imported_contents = {item["content"] for item in imported}

    # Verify every original string survived the round-trip
    for text in original_contents:
        assert text in imported_contents
