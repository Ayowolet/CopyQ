Clipboard Features
==================

Monitoring
----------

CopyQ-NG listens to the system clipboard using ``pynput`` and Qt's event
loop.  Every change is detected with a latency of **less than 5 milliseconds**
on all supported platforms.

Enabling and disabling
~~~~~~~~~~~~~~~~~~~~~~

* **GUI** – click the monitor icon in the system tray.  A green indicator
  means monitoring is active; grey means it is paused.
* **CLI** – start monitoring as a foreground process::

     copyq-ng monitor

  Add ``--background`` to detach it::

     copyq-ng monitor --background

* **Config** – set ``CLIPBOARD__MONITOR_ENABLED=false`` in your ``.env`` or
  ``config/default.yaml`` to keep the monitor off by default.

What is captured
~~~~~~~~~~~~~~~~

By default every clipboard change is captured.  You can exclude content
matching a regular expression via ``CLIPBOARD__EXCLUDE_PATTERN``.
Sensitive content (passwords detected heuristically) is captured but marked
for auto-clear; see *Privacy & Security* below.

---

Smart Classification
---------------------

The moment an item is captured the **ContentClassifier** analyses it and
attaches one or more *content-type* labels.  These labels drive the rest of
the intelligence stack (search filters, smart collections, preview rendering).

Supported content types
~~~~~~~~~~~~~~~~~~~~~~~

======================== ================================================================
Type tag                 How it is detected
======================== ================================================================
``text``                 Fallback for anything that does not match a more specific rule.
``code``                 Matches known language shebangs, keywords, or Pygments lexers.
``url``                 Matches ``http://`` / ``https://`` (optionally with path/query).
``file_path``           Matches absolute and relative paths (``/``, ``C:\``, ``~/``).
``json``                Valid JSON that parses without error.
``xml``                 Well-formed XML; HTML is a subset.
``yaml``                Valid YAML (heuristic; pure scalars are excluded).
``image``               Raw image data or a path to a recognised image format.
``pdf``                 Raw PDF bytes or a ``.pdf`` path.
``sql``                 Starts with a DML/DDL keyword (``SELECT``, ``INSERT``, …).
``credential``          Matches password / token heuristics; flagged for auto-clear.
======================== ================================================================

You can fine-tune thresholds and add custom patterns in
``config/default.yaml`` under the ``classifier`` key.

---

AI Features
-----------

CopyQ-NG exposes AI-powered actions directly in the item detail pane and via
CLI flags.  All AI calls are routed through a single ``AIService`` abstraction,
so you can swap back-ends without changing application code.

Back-end options
~~~~~~~~~~~~~~~~

* **Ollama (local)** – runs an LLM entirely on your machine.  No data leaves
  the network.  Requires a running Ollama server (default ``http://localhost:11434``).
* **OpenAI** – calls the OpenAI API.  Requires a valid API key stored in the
  keyring (``copyq-ng vault setup``).
* **Anthropic** – calls the Anthropic API with the same key-management flow.

Set the active back-end::

  export AI__BACKEND=ollama        # or openai | anthropic

Summarise
~~~~~~~~~

Select one or more items, then click **Summarise** (or run
``copyq-ng summarise <item-id>``).  The AI returns a concise summary that
is inserted as a new clipboard item tagged ``ai:summary``.

Translate
~~~~~~~~~

Click **Translate**, choose a target language from the dropdown, and click
*Go*.  The translation is stored as a sibling item tagged
``ai:translation:<lang>``.  From the CLI::

  copyq-ng translate --lang fr <item-id>

Entity extraction
~~~~~~~~~~~~~~~~~

When enabled (``AI__ENTITY_EXTRACTION=true``), every captured item is
silently run through an entity-extraction prompt.  Detected entities
(persons, organisations, dates, locations) are stored as metadata and
surfaced in the detail pane and in search filters.

Local-only mode
~~~~~~~~~~~~~~~

Set ``AI__BACKEND=ollama`` and leave all cloud API keys unset.  CopyQ-NG
will refuse to send data to any external endpoint; if Ollama is
unreachable the AI features degrade gracefully with a visible warning.

---

Search
------

CopyQ-NG indexes every captured item in real time using **Whoosh**.  On a
laptop with 100 000 items a typical query returns results in under 50 ms.

Query syntax
~~~~~~~~~~~~

* Plain words are combined with implicit ``AND``::

     clipboard manager python

* Use explicit boolean operators for more control::

     "import requests" OR "import httpx"
     language:python AND -framework:django

* Prefix a field name with a colon to restrict the search::

     tag:security
     type:code
     date:2024-06-*

Fuzzy search
~~~~~~~~~~~~

Toggle the *Fuzzy* switch (or pass ``--fuzzy`` on the CLI) to allow
typo-tolerant matching.  The similarity threshold is configurable
(``SEARCH__FUZZY_THRESHOLD``, default 85 on a 0-100 scale).

Saved searches
~~~~~~~~~~~~~~

Any query can be bookmarked:

1. Type your query in the search bar.
2. Click the **star** icon to save.
3. Saved searches appear in the *Saved* sidebar section for one-click
   recall.  They are also accessible via ``copyq-ng search --saved``.

Semantic search (optional)
~~~~~~~~~~~~~~~~~~~~~~~~~~

If ``SEARCH__SEMANTIC_ENABLED=true`` and an embedding model is configured,
CopyQ-NG performs an additional *meaning-based* search alongside the
keyword index.  Results from both sources are merged and ranked.

.. note::
   Semantic search is **in-memory only** in Sprint 1.  A persistent
   vector store (FAISS or ChromaDB) is planned for Sprint 2.

---

Smart Collections
-----------------

Smart collections are virtual tabs that populate themselves according to a
set of rules.  They are read-only; items inside them still live in their
original tab.

Built-in collections
~~~~~~~~~~~~~~~~~~~~

======================== ================================================
Collection               Rule
======================== ================================================
*All URLs*               ``type == url``
*Code Snippets*          ``type == code``
*Today*                  ``date == today``
*Favourites*             Item is starred
*Sensitive*              ``type == credential`` (requires vault access)
======================== ================================================

Custom collections
~~~~~~~~~~~~~~~~~~

1. Click **New Smart Collection** in the sidebar.
2. Enter a name and build a rule using the visual rule builder:
   * Pick a field (type, tag, date, source app, …).
   * Choose an operator (``is``, ``contains``, ``matches regex``, …).
   * Combine multiple predicates with ``AND`` / ``OR``.
3. Click *Save*.  The collection updates in real time as new items arrive.

---

Developer Tools
---------------

These features are gated behind the *Developer Tools* toggle in Settings
(enabled by default).

Syntax highlighting
~~~~~~~~~~~~~~~~~~~

Every item classified as ``code`` is rendered with **Pygments**, supporting
over 500 language grammars.  Language detection is automatic; you can
override it by clicking the language label in the preview pane and selecting
from the full list.

JSON / XML / YAML tree viewer
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Items classified as ``json``, ``xml``, or ``yaml`` are rendered as
collapsible, navigable trees.  Click any node to expand or copy its
sub-tree to the clipboard.

Regex tester
~~~~~~~~~~~~~

Open the *Regex Tester* from the detail-pane toolbar (or ``Ctrl+Shift+R``).

1. Paste or type a regular expression in the *Pattern* field.
2. Paste a candidate string in the *Input* field.
3. Match groups are highlighted in real time; named groups are listed below
   the input.

Diff viewer
~~~~~~~~~~~

Select **two** items, then click **Diff** in the toolbar.  A side-by-side
(or unified — toggle with the button in the diff header) diff is rendered
using Python's ``difflib``.

Git integration
~~~~~~~~~~~~~~~

When an item is captured while the active window belongs to a process
whose working directory is inside a git repository, CopyQ-NG automatically
attaches the following metadata:

* Current branch name
* HEAD commit hash (short)
* Repository root path

This metadata is displayed in the detail pane and can be used as a search
filter (``git_branch:main``).

---

Privacy & Security
------------------

Vault
~~~~~

The encrypted vault protects items you explicitly mark as *secure*.  Data
is encrypted with **AES-256-GCM**; the master password is never persisted.
Operations:

* **Lock / unlock** – the vault locks automatically after an idle timeout
  (configurable).  On macOS, Touch ID can be used for unlock; on Windows,
  Windows Hello is supported via the system keyring.
* **CLI access**::

     copyq-ng vault list
     copyq-ng vault add --label "AWS key"
     copyq-ng vault remove <id>

Auto-clear
~~~~~~~~~~

Items classified as ``credential`` are automatically removed from the
clipboard history after ``SECURITY__AUTO_CLEAR_TTL_SECONDS`` (default 300).
A banner in the item row indicates the remaining time.

URL sanitisation
~~~~~~~~~~~~~~~~~

All captured URLs are run through a sanitiser that strips common tracking
parameters (``utm_source``, ``fbclid``, ``gclid``, etc.) before the item is
stored.  The original URL is kept in the item metadata if you need it.

Audit log
~~~~~~~~~

Every vault read, write, and delete is recorded in an **HMAC-chained**
append-only log.  Because each entry's MAC covers the previous entry's hash,
the log cannot be silently truncated or rewritten.  View it with::

  copyq-ng audit log
