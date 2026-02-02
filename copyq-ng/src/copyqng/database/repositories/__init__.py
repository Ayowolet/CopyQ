"""Repository package — re-exports every concrete repository class."""

from copyqng.database.repositories.clipboard_repo import ClipboardRepository
from copyqng.database.repositories.tab_repo import TabRepository
from copyqng.database.repositories.tag_repo import TagRepository

__all__: list[str] = [
    "ClipboardRepository",
    "TabRepository",
    "TagRepository",
]
