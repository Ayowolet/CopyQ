Getting Started
===============

Installation
------------

.. note::
   Python **3.11 or later** is required.  Python 3.12 is the recommended
   version for the best performance and longest support window.

macOS
~~~~~

1. Install Python 3.11+ via `python.org <https://python.org>`_ or Homebrew::

     brew install python@3.12

2. Install Poetry (if not already present)::

     pip install poetry

3. Clone and install::

     git clone https://github.com/Ayowolet/CopyQ.git
     cd copyq-ng
     poetry install

Linux
~~~~~

1. Install Python 3.11+ through your distribution package manager.  Examples::

     # Ubuntu / Debian
     sudo apt install python3.12 python3.12-venv

     # Fedora
     sudo dnf install python3.12

2. Install Poetry::

     pip install poetry

3. Clone and install::

     git clone https://github.com/Ayowolet/CopyQ.git
     cd copyq-ng
     poetry install

   .. tip::
      For OCR support install ``pytesseract`` and the Tesseract binary::

        sudo apt install tesseract-ocr          # Debian / Ubuntu
        poetry run pip install pytesseract

Windows
~~~~~~~

1. Download and run the Python 3.12 installer from `python.org <https://python.org>`_.
   Make sure **"Add python to PATH"** is checked.
2. Open **PowerShell** and install Poetry::

     pip install poetry

3. Clone and install::

     git clone https://github.com/Ayowolet/CopyQ.git
     cd copyq-ng
     poetry install

---

First Launch
------------

Running the GUI for the first time triggers a short setup wizard:

1. **Welcome screen** – CopyQ-NG shows its version and a pointer to this
   documentation.  Click *Next*.
2. **Vault setup** – You are prompted to create a master password for the
   encrypted vault.  This password is **not** stored anywhere on disk; it
   is only used to derive the AES-256 key at runtime.  You can also set it
   up later via the CLI::

     poetry run copyq-ng vault setup

3. **AI backend** – Choose *None (local features only)*, *Ollama (local)*,
   *OpenAI*, or *Anthropic*.  If you select a cloud provider you will be
   asked for an API key; it is stored in the **OS keyring**, never in a
   plain-text file.  You can change or update this at any time::

     poetry run copyq-ng vault setup

4. **Clipboard monitor** – The monitor is enabled by default.  You can
   toggle it later from the system-tray icon or the *Settings* dialog.

After the wizard completes the main window appears and monitoring begins
immediately.

---

Quick Tour
----------

Once the application is running, here is a guided walkthrough of the core
features:

Adding your first item
~~~~~~~~~~~~~~~~~~~~~~

* Copy any text to the system clipboard.  Within milliseconds it appears at
  the top of the *Default* tab.
* The item is automatically classified (e.g. *plain text*, *URL*, *code*).

Searching
~~~~~~~~~

* Click the **search bar** at the top of the window (or press the
  configurable hotkey, default ``Ctrl+/`` on Linux/Windows, ``Cmd+/`` on
  macOS).
* Type a query.  CopyQ-NG searches the full text of every stored item using
  Whoosh.  Boolean operators (``AND``, ``OR``, ``NOT``) and quoted phrases
  are supported::

     "import requests" AND python

* Tick the *Fuzzy* toggle to enable typo-tolerant matching.

Tagging
~~~~~~~

* Select one or more items, then click the **Tag** button (or press ``T``).
* Type a tag name (existing tags appear as suggestions) and press *Enter*.
* Tags appear as coloured chips on each item and can be used as search
  filters.

Tabs
~~~~

* Click the **+** button next to the tab bar to create a new tab.
* Drag items between tabs, or right-click an item and choose *Move to tab*.
* Smart collections (rule-based virtual tabs) appear automatically once
  enough items accumulate.

---

Configuration
-------------

CopyQ-NG resolves settings from three sources.  Later sources override
earlier ones:

1. **Built-in defaults** – ``config/default.yaml`` ships with the
   repository and contains safe, sensible values for every option.
2. **Environment variables** – any variable listed in ``.env.example`` is
   honoured.  Nested keys use double-underscore notation, e.g.
   ``AI__BACKEND=ollama``.  Copy ``.env.example`` to ``.env`` in the project
   root to get started::

     cp .env.example .env
     # edit .env with your values

3. **CLI flags** – most ``copyq-ng`` sub-commands accept ``--option``
   flags that override everything else for that invocation.

Key settings at a glance:

============================================ ====================================================
Key                                          Description
============================================ ====================================================
``CLIPBOARD__MONITOR_ENABLED``               ``true`` / ``false`` – start monitoring on launch
``CLIPBOARD__MAX_ITEMS``                     Maximum number of items to retain (default 100 000)
``AI__BACKEND``                              ``ollama`` | ``openai`` | ``anthropic`` | ``none``
``AI__OLLAMA_URL``                           Base URL of the local Ollama server
``SEARCH__FUZZY_THRESHOLD``                  ``0``–``100`` (default 85)
``SECURITY__VAULT_ENABLED``                  Enable / disable encrypted vault
``SECURITY__AUTO_CLEAR_TTL_SECONDS``         TTL for sensitive-content auto-removal
``UI__THEME``                                ``dark`` | ``light`` | ``auto``
============================================ ====================================================
