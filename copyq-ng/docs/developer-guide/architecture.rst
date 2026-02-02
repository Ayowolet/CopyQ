Architecture
============

Overview
--------

CopyQ-NG follows a **layered, dependency-injected** architecture.  The
design borrows ideas from MVVM (Model-View-ViewModel) but is intentionally
pragmatic: there is no strict ViewModel class per screen.  Instead,
business logic lives in *service* objects that are wired together by a
central **DI container** (``dependency_injector``).  Both the PyQt6 UI
layer and the Typer CLI resolve their dependencies through the same
container, which guarantees identical behaviour regardless of how the user
enters the application.

Key design principles:

* **Async I/O everywhere** – database access uses ``aiosqlite``; clipboard
  capture and AI calls are non-blocking.  The Qt event loop and ``asyncio``
  are bridged via a small helper in ``app.container``.
* **Single source of truth** – ``AppSettings`` (Pydantic) loads configuration
  from YAML + environment variables once at startup; every service receives
  the same settings object.
* **Testability** – because every dependency is injected, unit tests can
  substitute fakes or mocks without patching module-level globals.

---

Module Map
----------

The table below maps each top-level package inside ``src/copyqng/`` to its
responsibility.

===================== ============================================================
Package               Responsibility
===================== ============================================================
``app``               Application bootstrap.  ``settings.py`` builds the merged
                      configuration object; ``container.py`` declares all DI
                      providers and wires the dependency graph.
``models``            SQLAlchemy ORM definitions.  One module per entity:
                      ``clipboard_item``, ``tab``, ``tag``, ``metadata``.
``database``          Async engine / session factory (``engine.py``) and the
                      generic ``BaseRepository[T]`` plus concrete repository
                      implementations (``clipboard_repo``, ``tab_repo``, …).
``intelligence``      The "brain" of the app: content classification
                      (``classifier``), AI back-end abstraction
                      (``ai_service``), duplicate detection
                      (``deduplication``), and rule-based virtual tabs
                      (``smart_collections``).
``search``            Whoosh index management (``index.py``) and the query
                      layer – boolean, fuzzy, and optional semantic filters
                      (``filters.py``).
``security``          Encrypted vault (``vault``), AES-256-GCM primitives
                      (``encryption``), HMAC-chained audit log
                      (``audit_log``), URL/token scrubbing
                      (``sanitizer``), and TTL-based auto-clear
                      (``auto_clear``).
``ui``                PyQt6 widgets.  ``main_window`` is the root
                      ``QMainWindow``; ``preview_panel`` renders rich
                      content; ``search_bar`` provides live incremental
                      search.
``cli``               Typer application.  ``main.py`` is the CLI entry-point;
                      sub-commands live in ``clipboard_monitor``,
                      ``vault_commands``, etc.
``automation``        The rule engine that evaluates predicates for smart
                      collections.
``utils``             Cross-cutting helpers: structured logging (via
                      ``structlog``), path utilities, and shared constants.
===================== ============================================================

---

Data Flow
---------

The following sequence describes what happens from the moment a user copies
text to the point where it appears in the UI:

::

    ┌─────────────┐
    │  OS Clipboard│  (user presses Ctrl+C)
    └──────┬──────┘
           │  pynput detects change
           ▼
    ┌─────────────────┐
    │ ClipboardMonitor│  (cli.clipboard_monitor)
    └──────┬──────────┘
           │  raw text / bytes
           ▼
    ┌─────────────────┐
    │  ContentClassifier│  assigns type tags (code, url, …)
    └──────┬──────────┘
           │  typed item
           ▼
    ┌─────────────────┐
    │  Sanitizer       │  strips tracking params from URLs,
    │                  │  flags credentials for auto-clear
    └──────┬──────────┘
           │  sanitised item
           ▼
    ┌─────────────────┐
    │  Deduplication   │  exact + fuzzy; drops or merges duplicates
    └──────┬──────────┘
           │  unique item
           ▼
    ┌─────────────────┐
    │  ClipboardRepo   │  persists to SQLite via SQLAlchemy
    └──────┬──────────┘
           │  persisted item (with PK)
           ├──────────────────────────┐
           ▼                          ▼
    ┌─────────────────┐     ┌──────────────────┐
    │  SearchIndex     │     │  UI Notification │
    │  (Whoosh update) │     │  (Qt signal)     │
    └─────────────────┘     └──────────────────┘

If AI entity extraction is enabled, an additional async task is spawned
after the DB insert to run the entity-extraction prompt and store the
results as metadata.

---

Adding a New Feature
--------------------

The following checklist describes how a typical feature travels through
the codebase, illustrated with a hypothetical "bookmark" feature:

1. **Model** – add a ``Bookmark`` class in ``models/bookmark.py`` using
   SQLAlchemy's declarative base.  Define columns, relationships, and any
   constraints.

2. **Migration** – generate an Alembic migration::

     alembic revision --autogenerate -m "add bookmarks table"

   Review the generated script in ``alembic/versions/`` before applying::

     alembic upgrade head

3. **Repository** – create ``database/repositories/bookmark_repo.py``.
   Inherit from ``BaseRepository[Bookmark]`` and add any query methods
   that go beyond CRUD.

4. **Service** (if needed) – if the feature has business logic beyond
   simple persistence, create a service class (e.g.
   ``intelligence/bookmark_service.py``) that orchestrates the repository
   and any external calls.

5. **Wire in the container** – register the new repository and/or service
   as providers in ``app/container.py``::

       bookmark_repo = providers.Factory(BookmarkRepo, session=session)
       bookmark_service = providers.Factory(BookmarkService, repo=bookmark_repo)

6. **Expose in UI and/or CLI** – add a button or menu item in the relevant
   ``ui/`` widget, and/or a sub-command in ``cli/``.  Both resolve
   ``bookmark_service`` from the container.

7. **Tests** – write unit tests for the service and integration tests for
   the repository (using an in-memory SQLite fixture).  Target > 85 %
   coverage for the new code.

8. **Docs** – if the feature is user-facing, add an entry in the
   appropriate ``user-guide/*.rst`` file.  If it exposes public APIs,
   add ``automodule`` directives to ``api/index.rst``.

---

Testing Strategy
----------------

Tests are organised into three layers:

Unit tests (``tests/unit/``)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~
* Cover individual functions and methods in isolation.
* All external dependencies (DB, AI backends, keyring, filesystem) are
  mocked or stubbed via ``unittest.mock`` / ``pytest-mock``.
* Should run in milliseconds; the full unit suite completes in seconds.

Integration tests (``tests/integration/``)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
* Spin up an **in-memory SQLite** database (via ``aiosqlite``) and run
  repository round-trips against real SQLAlchemy sessions.
* Verify that the ORM mapping, migrations, and query logic work end to
  end.
* AI and keyring calls are still mocked; the goal is to test the
  *data layer* without external services.

UI / smoke tests (``tests/ui/``)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
* Use ``pytest-qt`` to instantiate widgets and simulate user interactions.
* Kept minimal; the intention is to catch crashes and wiring errors, not
  to duplicate business-logic tests.
* Require a display server (``QT_QPA_PLATFORM=offscreen`` is set in CI).

Shared fixtures (``tests/conftest.py``)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
* ``async_session`` – yields a transactional ``AsyncSession`` backed by an
  in-memory SQLite; rolled back after each test.
* ``container`` – returns a pre-wired ``Container`` instance with fake
  providers suitable for unit tests.
* ``tmp_config`` – writes a minimal ``default.yaml`` into a ``tmp_path``
  and patches ``AppSettings`` to read from it.

---

Database & Migrations
---------------------

CopyQ-NG uses **Alembic** for managing schema changes.  The
``alembic/env.py`` is configured for *async* operation so that it works
seamlessly with ``aiosqlite``.

Writing a migration
~~~~~~~~~~~~~~~~~~~

1. Make your model changes in ``models/``.
2. Run::

     alembic revision --autogenerate -m "short description"

3. Alembic compares the current database state (or the metadata it imports
   from your models) against the ORM definitions and generates a script in
   ``alembic/versions/``.
4. **Review** the generated ``upgrade()`` and ``downgrade()`` functions.
   Autogenerate is helpful but not infallible – it cannot detect
   column-level constraint changes or data migrations.
5. Apply::

     alembic upgrade head

Rolling back
~~~~~~~~~~~~~

::

  alembic downgrade -1      # roll back one revision
  alembic downgrade base    # roll back everything
