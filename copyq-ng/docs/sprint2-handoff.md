# Sprint 2 Handoff Document

This document is the canonical reference for anyone picking up work after
Sprint 1.  Read it alongside `docs/developer-guide/architecture.rst` and
`CONTRIBUTING.md`.

---

## Sprint 1 Summary

Sprint 1 delivered a fully functional, single-machine clipboard manager
across eight capability categories:

| Category | What was shipped |
|---|---|
| **Core** | Real-time clipboard monitoring (<5 ms latency), SQLite persistence (100 K+ items), tab management, drag-and-drop |
| **Intelligence** | Auto-classification of 10+ content types, AI summarise/translate (Ollama / OpenAI / Anthropic), duplicate detection, smart collections, OCR (system pytesseract) |
| **Search** | Whoosh full-text index, boolean operators, fuzzy matching, saved searches, optional in-memory semantic search |
| **Developer Tools** | Pygments syntax highlighting (500+ langs), JSON/XML/YAML tree viewer, regex tester, diff viewer, Git-branch metadata tagging |
| **Security** | AES-256-GCM encrypted vault, HMAC-chained audit log, URL sanitisation, auto-clear for credentials, keyring-based API key storage |
| **UI** | Dark/light/auto themes, list & grid views, rich preview (Markdown, code, images, PDFs), system tray icon |
| **CLI** | Full Typer CLI covering every GUI feature, monitor mode, import/export, tab and vault sub-commands |
| **Privacy** | Local-only AI mode, biometric unlock (macOS Touch ID / Windows Hello), no plaintext secrets on disk |

### Architecture decisions made

* **dependency\_injector** chosen over hand-rolled or alternative DI
  frameworks (see ADR-001).  Rationale: mature, typed, works well with
  both sync and async code.
* **aiosqlite + SQLAlchemy** for all database access (ADR-002).  Keeps the
  event loop unblocked; single-file SQLite is ideal for a local-first app.
* **Whoosh** over heavier search engines (ADR-003).  Zero external
  dependencies; acceptable performance at 100 K items.
* **AES-256-GCM + HMAC chain** for the vault and audit log (ADR-004).
  Provides authenticated encryption and a tamper-evident log without
  requiring a database-level audit extension.

### Test coverage status

* Unit tests: **89 %** line coverage across `src/copyqng/`.
* Integration tests cover all repository round-trips and the full
  classifier pipeline.
* UI smoke tests cover the main window, search bar, and preview panel.
* Overall CI gate: > 85 % (enforced).

---

## Known Limitations (Sprint 1)

These are deliberate deferrals, not bugs.  Do not file issues for them.

1. **No network sync** – clipboard history is local only.  Cross-device
   sync is the top Sprint 2 priority.
2. **No browser extension integration** – Chrome/Firefox/Safari extensions
   are out of scope until Sprint 2 delivers a REST API layer.
3. **Semantic search is optional and in-memory only** – the embedding index
   is rebuilt on every restart.  A persistent vector store is needed for
   production use.
4. **OCR requires a system-level pytesseract install** – bundling Tesseract
   into the PyInstaller package is planned for Sprint 2.
5. **AI features require either a local Ollama server or valid cloud API
   keys** – there is no bundled model or free tier.

---

## Sprint 2 Scope (Proposed)

| Priority | Feature | Notes |
|---|---|---|
| P0 | **Cross-device sync** | WebSocket or P2P; design TBD |
| P0 | **Browser extension** | Chrome, Firefox, Safari; consumes the REST API |
| P1 | **Mobile apps** | iOS + Android via REST API |
| P1 | **Plugin system + marketplace** | Signed plugins, discovery UI |
| P1 | **Advanced AI** | Conversation history, context-aware suggestions |
| P2 | **Performance for 1 M+ items** | Query and insert benchmarks; index tuning |
| P2 | **Persistent semantic search** | FAISS or ChromaDB back-end |
| P2 | **Cloud backup** | End-to-end encrypted; opt-in |
| P3 | **Usage analytics** | Opt-in telemetry; privacy-preserving aggregation |
| P3 | **Accessibility audit** | WCAG 2.1 AA compliance review |

---

## Technical Debt to Address

| Item | Why it matters |
|---|---|
| Replace in-memory semantic search with a persistent vector store (FAISS, ChromaDB) | Current index is lost on restart; unusable for large histories |
| Add proper connection pooling for non-SQLite back-ends | Needed if Sprint 2 introduces a shared server database |
| Write load tests for 100 K+ item scenarios | No regression safety net for the performance targets we advertise |
| Improve CI: add macOS and Windows runners | Linux-only CI masks platform-specific bugs (keyring, clipboard, paths) |
| Profile memory usage under sustained clipboard monitoring | Clipboard content can be large (images); long-running processes may leak |

---

## API Stability

The following interfaces are considered **stable** for Sprint 2.  Changes to
these surfaces require a deprecation cycle or a version bump.

* **All Repository methods** – the `BaseRepository[T]` contract
  (`add`, `get`, `list`, `update`, `delete`, `count`) is frozen.
* **ContentClassifier.classify()** – the return type
  (`ClassificationResult`) and its fields are stable.
* **AppSettings field names and nesting** – changing a setting name is a
  breaking change; use aliases for renames.
* **Container provider names** – other code resolves services by string
  name; renaming a provider breaks consumers.
* **SearchIndex.add\_item() / search()** – the public method signatures
  and the `SearchResult` dataclass.
* **SecureVault public methods** – `lock`, `unlock`, `add`, `get`,
  `remove`, `list`, `audit_log`.

---

## Files Changed (Summary)

| Directory | Approximate file count | Description |
|---|---|---|
| `src/copyqng/app/` | 2 | Settings + DI container |
| `src/copyqng/models/` | 4 | ORM models |
| `src/copyqng/database/` | 6 | Engine, session, 4 repositories |
| `src/copyqng/intelligence/` | 4 | Classifier, AI service, dedup, smart collections |
| `src/copyqng/search/` | 2 | Index, filters |
| `src/copyqng/security/` | 5 | Vault, encryption, audit log, sanitizer, auto-clear |
| `src/copyqng/ui/` | 5+ | Main window + supporting widgets |
| `src/copyqng/cli/` | 4+ | CLI entry-point + sub-commands |
| `src/copyqng/automation/` | 2 | Rule engine |
| `src/copyqng/utils/` | 3+ | Logging, paths, constants |
| `tests/` | 30+ | Unit, integration, UI tests |
| `config/` | 1 | `default.yaml` |
| `alembic/` | 3+ | env.py, base migration, initial schema |
| `docs/` | 8 | Sphinx docs (this file included) |
| `packaging/` | 5 | PyInstaller spec, desktop file, systemd unit, Info.plist |

---

## How to Onboard

1. Read `docs/developer-guide/architecture.rst` – understand the layers
   and the DI container before touching any code.
2. Run `poetry install --with dev` – installs everything you need,
   including test and lint tools.
3. Run `poetry run pytest` – every test in the suite should pass on a
   fresh checkout.  If something fails, open an issue before continuing.
4. Read `CONTRIBUTING.md` – covers branching, commit conventions, the
   pre-commit setup, and PR expectations.
5. Pick an issue from the **Sprint 2 backlog** (tagged
   `sprint-2` in GitHub Issues) and assign yourself.  If the issue is
   unclear, ask in the project's discussion channel before starting work.
