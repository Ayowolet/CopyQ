Contributing to CopyQ-NG
=========================

The primary contributing guidelines — fork workflow, code style, PR
checklist, and bug-report format — live in the repository root file
`CONTRIBUTING.md <../../CONTRIBUTING.md>`_.  This page adds context that is
useful specifically for developers who are already familiar with the
project internals.

---

Running the Full Test Suite
----------------------------

Make sure development dependencies are installed::

  poetry install --with dev

Run every test with coverage reporting::

  poetry run pytest --cov=copyqng --cov-report=term-missing --cov-fail-under=85

The ``--cov-fail-under=85`` flag mirrors the CI gate.  If you are adding a
large new module, write the tests *before* pushing so that you can iterate
locally without waiting for CI.

To run only a specific layer::

  poetry run pytest tests/unit/                # unit tests
  poetry run pytest tests/integration/         # integration tests
  poetry run pytest tests/ui/ --timeout=30     # UI / smoke tests

---

Pre-commit Setup
----------------

CopyQ-NG ships a ``.pre-commit-config.yaml`` that runs:

* **black** – formatting
* **ruff** – linting (subsumes flake8, isort, pyupgrade, …)
* **mypy --strict** – type checking
* **pytest (unit only)** – a fast sanity check on every commit

Install once per clone::

  pre-commit install

If a hook fails the commit is aborted; fix the flagged issues, ``git add``
the corrected files, and retry the commit.  Do **not** use
``--no-verify`` unless you have a documented reason.

---

Architecture Decision Records (ADRs)
-------------------------------------

Significant design choices are recorded as lightweight ADRs in
``docs/adr/``.  Each file follows the
`Nygard template <https://github.com/joatmon08/writing-adr>`_:

* **Title** – short decision statement
* **Status** – Proposed / Accepted / Deprecated / Superseded
* **Context** – the situation that necessitated the decision
* **Decision** – what was chosen and why
* **Consequences** – trade-offs and implications

When you propose a change that affects the overall architecture (new
dependency, removal of a layer, change in concurrency model) open a PR
with a new ADR *first*, get it accepted, and then implement.

Existing ADRs referenced during Sprint 1:

* ``ADR-001`` – Choosing ``dependency_injector`` over ``inject`` and
  hand-rolled DI
* ``ADR-002`` – Async-first database access with ``aiosqlite``
* ``ADR-003`` – Whoosh over Elasticsearch for local full-text search
* ``ADR-004`` – AES-256-GCM + HMAC-chained audit log for the vault

---

Sprint 2 Scope and Known Limitations
--------------------------------------

The items below are *not* bugs — they are deliberate deferrals to Sprint 2.
Do not file issues for them; instead refer to the
`docs/sprint2-handoff.md <../../docs/sprint2-handoff.md>`_ document for the
full backlog and rationale.

Deferrals
~~~~~~~~~

* **Network / cross-device sync** – no sync mechanism exists yet.  A
  WebSocket or P2P design is under consideration for Sprint 2.
* **Browser extension** – integration with Chrome, Firefox, and Safari
  extensions is out of scope for Sprint 1.
* **Persistent semantic search** – the embedding index is in-memory only;
  it is lost on restart.  A persistent vector store (FAISS / ChromaDB) is
  the Sprint 2 target.
* **OCR robustness** – OCR works but requires a system-level
  ``pytesseract`` install.  Bundling Tesseract into the PyInstaller package
  is planned for Sprint 2.
* **Mobile clients** – iOS and Android apps are Sprint 2 scope; they will
  consume a REST API layer that does not yet exist.
* **Plugin marketplace** – the plugin system is architecturally
  straightforward but the marketplace UI and signing infrastructure are
  deferred.

Known technical debt
~~~~~~~~~~~~~~~~~~~~~

* In-memory semantic search loses state on restart.
* No connection pooling for hypothetical non-SQLite back-ends.
* Load tests for 100 K+ items have not yet been written.
* CI currently runs only on Linux; macOS and Windows runners are planned.
* Memory profiling under sustained clipboard monitoring has not been done.
