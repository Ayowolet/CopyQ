# Contributing to CopyQ-NG

Thank you for your interest in contributing.  This document provides the
guidelines and workflow that keep the project consistent and maintainable.

---

## Table of Contents

1. [Getting Started](#getting-started)
2. [Branch & Workflow](#branch--workflow)
3. [Code Style](#code-style)
4. [Writing Tests](#writing-tests)
5. [Submitting a Pull Request](#submitting-a-pull-request)
6. [Reporting Bugs](#reporting-bugs)
7. [Code of Conduct](#code-of-conduct)

---

## Getting Started

1. **Fork** the repository on GitHub.
2. **Clone** your fork locally:
   ```bash
   git clone https://github.com/<your-handle>/CopyQ.git
   cd copyq-ng
   ```
3. **Install** development dependencies:
   ```bash
   poetry install --with dev
   ```
4. **Install pre-commit hooks** so that linting and formatting run
   automatically on every commit:
   ```bash
   pre-commit install
   ```
5. Fetch the latest `master` from upstream before starting any work:
   ```bash
   git remote add upstream https://github.com/Ayowolet/CopyQ.git
   git fetch upstream
   git checkout master
   git merge upstream/master
   ```

---

## Branch & Workflow

| Step | Action |
|---|---|
| 1 | Create a **feature branch** off `master`: `git checkout -b feature/short-description` |
| 2 | Make your changes in small, focused commits (see *Commit messages* below) |
| 3 | Push to your fork: `git push -u origin feature/short-description` |
| 4 | Open a **Pull Request** against `master` on the upstream repository |
| 5 | Address any review feedback; force-push to the *same* branch |
| 6 | A maintainer merges once CI is green and the review is approved |

### Commit messages

Follow [Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<scope>): <short summary>

[optional body]

[optional footer(s)]
```

Common types: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `perf`.

Example:
```
feat(search): add fuzzy matching to saved-search queries

Uses rapidfuzz WRatio with a configurable threshold (default 85).
Closes #42
```

---

## Code Style

CopyQ-NG enforces a strict formatting and typing standard.  All checks run
automatically via pre-commit, but you can also run them manually:

| Tool | Command | Purpose |
|---|---|---|
| **black** | `poetry run black src/ tests/` | Deterministic code formatting |
| **ruff** | `poetry run ruff check src/ tests/` | Fast linting (replaces flake8 + isort + more) |
| **mypy** | `poetry run mypy --strict src/` | Static type checking in strict mode |

### Rules at a glance

* All public functions and methods **must** have type annotations.
* All public modules, classes, and functions **must** have docstrings
  (Google style — see `napoleon_google_docstring` in Sphinx config).
* Imports are sorted by `ruff` (`isort` rules); do not manually reorder.
* Line length limit: **100 characters** (configured in `pyproject.toml`).
* No `# type: ignore` comments without a accompanying `# noqa` justification
  comment explaining why the suppression is necessary.

---

## Writing Tests

### Tooling

* **pytest** is the test runner.
* **pytest-asyncio** for async coroutine tests.
* **pytest-cov** for coverage reporting.
* Fixtures live in `tests/conftest.py` (root) and per-package
  `conftest.py` files.

### Coverage target

The project targets **> 85 % line coverage** across `src/copyqng/`.  CI will
fail if coverage drops below this threshold.

### Guidelines

1. Every new public function or method must have at least one unit test.
2. Integration tests (e.g. repository round-trips against an in-memory
   SQLite database) live in `tests/integration/`.
3. UI tests use `pytest-qt` and are kept minimal — prefer testing the
   underlying logic without spinning up a full `QApplication` where
   possible.
4. Use `tmp_path` (pytest built-in) for any test that touches the filesystem;
   never write to the project tree during a test run.
5. Mock external services (AI backends, keyring) via `unittest.mock` or
   `pytest-mock`; tests must be hermetic and reproducible offline.

### Running tests

```bash
# Full suite with coverage
poetry run pytest --cov=copyqng --cov-report=term-missing

# Single file
poetry run pytest tests/unit/test_classifier.py

# Only integration tests
poetry run pytest tests/integration/
```

---

## Submitting a Pull Request

1. Make sure your branch is **up to date** with `master`:
   ```bash
   git fetch upstream
   git rebase upstream/master
   ```
2. Ensure **all CI checks pass** locally before pushing:
   ```bash
   poetry run pytest
   poetry run ruff check src/ tests/
   poetry run mypy --strict src/
   poetry run black --check src/ tests/
   ```
3. Open a PR and fill in the template:
   * **What changed and why** — link to the relevant issue if one exists.
   * **How to test** — steps a reviewer can follow to verify the change.
   * **Screenshots** — if the change touches the UI.
4. Keep PRs **focused**.  One logical change per PR; if the work naturally
   splits into several pieces, submit them as separate PRs in dependency
   order.
5. A maintainer will review within a reasonable timeframe.  Be responsive
   to feedback; do not abandon the PR without comment.

---

## Reporting Bugs

1. **Search** existing issues before filing a new one.
2. Use the **Bug Report** issue template (`.github/ISSUE_TEMPLATE/bug_report.md`).
3. Include:
   * OS, Python version, and CopyQ-NG version (`copyq-ng --version`).
   * Minimal reproduction steps.
   * Expected vs. actual behaviour.
   * Relevant log output (`copyq-ng logs`).
4. If the bug is a **security issue** (e.g. vault bypass, data leak), do
   **not** open a public issue.  Email the maintainers directly or use
   GitHub's private vulnerability-reporting feature.

---

## Code of Conduct

This project adopts the
[Contributor Covenant](https://www.contributor-covenant.org/version/2/1/code_of_conduct),
version 2.1.  By participating you agree to uphold a welcoming and inclusive
environment.  Instances of abusive, harassing, or otherwise unacceptable
behaviour may be reported to the maintainers.
