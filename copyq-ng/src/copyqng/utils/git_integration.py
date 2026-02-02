"""Git repository detection and info extraction for clipboard content."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import structlog

logger = structlog.get_logger(__name__)


@dataclass
class GitInfo:
    """Extracted information from a Git context."""
    repo_path: str
    branch_name: str
    commit_hash: str | None = None
    is_diff: bool = False
    diff_stats: str | None = None  # e.g., "3 files changed, 12 insertions(+), 5 deletions(-)"
    commit_message: str | None = None


class GitIntegration:
    """Detects Git repositories and extracts metadata from clipboard content."""

    @staticmethod
    def detect_repo(path: str | Path) -> "GitRepo | None":
        """Try to find a Git repo at or above the given path."""
        try:
            import git
            repo = git.Repo(str(path), search_parent_directories=True)
            return GitRepo(repo)
        except Exception:
            return None

    @staticmethod
    def is_diff(content: str) -> bool:
        """Check if clipboard content looks like a unified diff."""
        lines = content.split("\n")
        has_diff_header = any(line.startswith("diff --git") or line.startswith("---") for line in lines[:10])
        has_hunks = any(line.startswith("@@") for line in lines[:30])
        return has_diff_header and has_hunks

    @staticmethod
    def is_commit_message(content: str) -> bool:
        """Heuristic: short text with common commit patterns."""
        lines = content.strip().split("\n")
        if len(lines) > 10 or len(lines[0]) > 200:
            return False
        first_line = lines[0]
        # Common prefixes
        prefixes = ["feat:", "fix:", "chore:", "docs:", "refactor:", "test:", "ci:", "build:", "style:"]
        return any(first_line.lower().startswith(p) for p in prefixes)

    @staticmethod
    def extract_branch_name(content: str) -> str | None:
        """Try to extract a branch name from content (e.g., from `git checkout` output)."""
        import re
        # Patterns: "Switched to branch 'xxx'" or "* xxx" or just a valid branch name
        m = re.search(r"(?:Switched to (?:a new )?branch '|branch )([^'\n]+)", content)
        if m:
            return m.group(1).strip()
        # Single line that looks like a branch name (no spaces, starts with alpha)
        stripped = content.strip()
        if " " not in stripped and "/" in stripped and len(stripped) < 100:
            return stripped
        return None


class GitRepo:
    """Wrapper around a git.Repo instance."""

    def __init__(self, repo: object) -> None:
        self._repo = repo

    @property
    def path(self) -> str:
        """Absolute path to the repository working directory."""
        return str(self._repo.working_dir)  # type: ignore[attr-defined]

    @property
    def branch(self) -> str:
        """Name of the currently checked-out branch, or 'HEAD (detached)'."""
        try:
            return str(self._repo.active_branch)  # type: ignore[attr-defined]
        except TypeError:
            return "HEAD (detached)"

    @property
    def commit_hash(self) -> str:
        """Full SHA-1 hex digest of HEAD."""
        return self._repo.head.commit.hexsha  # type: ignore[attr-defined]

    def get_diff_stats(self) -> str:
        """Get a summary of uncommitted changes."""
        try:
            diff = self._repo.git.diff("--stat")  # type: ignore[attr-defined]
            return diff if diff else "No changes"
        except Exception:
            return "Unable to get diff"
