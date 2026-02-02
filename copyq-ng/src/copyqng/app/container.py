"""Dependency-injector IoC container for CopyQ-NG.

Every singleton and factory that the application needs is declared here.
Modules obtain collaborators by injecting providers rather than
importing concrete classes directly.  Wire the container at startup::

    container = Container()
    container.config.from_dict(settings.model_dump())
    container.wire(modules=[...])

Design notes
------------
* **Engine** is a ``Singleton`` -- there is exactly one ``AsyncEngine`` for
  the lifetime of the process.
* **Session factory** is also a ``Singleton`` (it is a *factory object*, not
  a session itself).  Individual repositories receive the factory and
  create sessions on demand.
* Every repository is a ``Factory`` provider so that each injection site
  gets a fresh instance (repositories are lightweight and stateless apart
  from the session factory reference).
* Intelligence and search singletons are expensive to initialise (model
  loading, index opening) so they are created lazily on first access.
"""

from __future__ import annotations

from dependency_injector import containers, providers

from copyqng.app.settings import (
    AISettings,
    AppSettings,
    SearchSettings,
    SecuritySettings,
)
from copyqng.database.engine import create_engine_instance
from copyqng.database.repositories.clipboard_repo import ClipboardRepository
from copyqng.database.repositories.tab_repo import TabRepository
from copyqng.database.repositories.tag_repo import TagRepository
from copyqng.database.session import create_session_factory
from copyqng.intelligence.ai_service import AIService
from copyqng.intelligence.classifier import ContentClassifier
from copyqng.intelligence.deduplication import DuplicationDetector
from copyqng.intelligence.ocr import OCRService
from copyqng.intelligence.smart_collections import SmartCollectionManager
from copyqng.search.index import SearchIndex
from copyqng.security.audit_log import AuditLogger
from copyqng.security.auto_clear import AutoClearManager
from copyqng.security.sanitizer import URLSanitizer
from copyqng.security.vault import SecureVault


class Container(containers.DeclarativeContainer):
    """Top-level IoC container.

    Wire it after construction so that ``@inject`` decorators in the
    target modules can resolve providers automatically::

        container = Container()
        container.wire(modules=["copyqng.clipboard", "copyqng.gui.main_window"])
    """

    # ------------------------------------------------------------------
    # Configuration overlay (populated at runtime from AppSettings)
    # ------------------------------------------------------------------
    config = providers.Configuration()

    # ------------------------------------------------------------------
    # Settings  (single source of truth, shared with everything)
    # ------------------------------------------------------------------
    settings = providers.Singleton(AppSettings)

    # ------------------------------------------------------------------
    # Database layer
    # ------------------------------------------------------------------

    # The async SQLAlchemy engine -- one per process.
    engine = providers.Singleton(
        create_engine_instance,
        db_url=settings.database.url,
    )

    # The ``async_sessionmaker`` factory object -- also one per process.
    # Repositories call it to obtain individual sessions.
    session_factory = providers.Singleton(
        create_session_factory,
        engine=engine,
    )

    # ------------------------------------------------------------------
    # Repositories  (lightweight; one per injection site)
    # ------------------------------------------------------------------

    clipboard_repo = providers.Factory(
        ClipboardRepository,
        session_factory=session_factory,
    )

    tab_repo = providers.Factory(
        TabRepository,
        session_factory=session_factory,
    )

    tag_repo = providers.Factory(
        TagRepository,
        session_factory=session_factory,
    )

    # ------------------------------------------------------------------
    # Intelligence layer
    # ------------------------------------------------------------------

    # ContentClassifier has no heavy external deps -- safe as a singleton.
    classifier = providers.Singleton(ContentClassifier)

    # AIService wraps the chosen LLM backend; initialised lazily.
    ai_service = providers.Singleton(
        AIService,
        ai_settings=settings.ai.cast(AISettings),
    )

    # Deduplication detector (hashing + fuzzy matching state).
    deduplication = providers.Singleton(DuplicationDetector)

    # OCR service (wraps pytesseract if available).
    ocr_service = providers.Singleton(OCRService)

    # Smart-collection manager -- needs the classifier to categorise items.
    smart_collections = providers.Singleton(
        SmartCollectionManager,
        classifier=classifier,
    )

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------

    search_index = providers.Singleton(
        SearchIndex,
        search_settings=settings.search.cast(SearchSettings),
    )

    # ------------------------------------------------------------------
    # Security
    # ------------------------------------------------------------------

    vault = providers.Singleton(
        SecureVault,
        security_settings=settings.security.cast(SecuritySettings),
    )

    audit_logger = providers.Singleton(
        AuditLogger,
        settings=settings,
    )

    sanitizer = providers.Singleton(URLSanitizer)

    auto_clear = providers.Singleton(
        AutoClearManager,
        security_settings=settings.security.cast(SecuritySettings),
    )
