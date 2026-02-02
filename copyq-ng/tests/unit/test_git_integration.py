"""Unit tests for GitIntegration – diff validation, commit-message
detection, and branch-name extraction."""

import pytest

from copyqng.utils.git_integration import GitIntegration, GitInfo


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------


@pytest.fixture
def git() -> GitIntegration:
    return GitIntegration()


# ---------------------------------------------------------------------------
# Unified diff detection
# ---------------------------------------------------------------------------


VALID_DIFF = """\
diff --git a/main.py b/main.py
index 1234567..abcdefg 100644
--- a/main.py
+++ b/main.py
@@ -1,3 +1,4 @@
 import os
+import sys
 def main():
     pass
"""

NOT_A_DIFF = "This is just a normal paragraph of text."


class TestIsDiff:
    def test_is_diff_valid_unified_diff(self, git: GitIntegration):
        assert git.is_diff(VALID_DIFF) is True

    def test_is_diff_not_a_diff(self, git: GitIntegration):
        assert git.is_diff(NOT_A_DIFF) is False

    def test_is_diff_empty_string(self, git: GitIntegration):
        assert git.is_diff("") is False

    def test_is_diff_partial_header_only(self, git: GitIntegration):
        """Only the 'diff --git' line without hunks."""
        partial = "diff --git a/x b/x\n"
        # Implementation may still accept this; at minimum must not crash
        result = git.is_diff(partial)
        assert isinstance(result, bool)


# ---------------------------------------------------------------------------
# Commit-message detection
# ---------------------------------------------------------------------------


class TestIsCommitMessage:
    def test_is_commit_message_feat_prefix(self, git: GitIntegration):
        msg = "feat: add new clipboard sync feature"
        assert git.is_commit_message(msg) is True

    def test_is_commit_message_fix_prefix(self, git: GitIntegration):
        msg = "fix: resolve crash on startup"
        assert git.is_commit_message(msg) is True

    def test_is_commit_message_long_text_returns_false(self, git: GitIntegration):
        """A multi-paragraph essay is not a commit message."""
        msg = (
            "This is a very long piece of text that spans many lines and does "
            "not follow any conventional commit-message format whatsoever. It "
            "just keeps going and going with no structure or prefix.\n\n"
            "Second paragraph for good measure.\n\n"
            "Third paragraph to push past any reasonable length limit that the "
            "detector might apply."
        )
        assert git.is_commit_message(msg) is False

    def test_is_commit_message_docs_prefix(self, git: GitIntegration):
        msg = "docs: update README with installation steps"
        assert git.is_commit_message(msg) is True

    def test_is_commit_message_chore_prefix(self, git: GitIntegration):
        msg = "chore: bump dependency versions"
        assert git.is_commit_message(msg) is True


# ---------------------------------------------------------------------------
# Branch-name extraction
# ---------------------------------------------------------------------------


class TestExtractBranchName:
    def test_extract_branch_name_switched_to(self, git: GitIntegration):
        """'Switched to branch' output from git checkout."""
        output = "Switched to branch 'develop'"
        assert git.extract_branch_name(output) == "develop"

    def test_extract_branch_name_feature_slash(self, git: GitIntegration):
        output = "Switched to a new branch 'feature/add-search'"
        assert git.extract_branch_name(output) == "feature/add-search"

    def test_extract_branch_name_no_match(self, git: GitIntegration):
        """When the text does not look like a branch-switch message, return None."""
        output = "fatal: pathspec 'nope' did not match any file(s)"
        assert git.extract_branch_name(output) is None

    def test_extract_branch_name_already_on(self, git: GitIntegration):
        """git checkout when already on the target branch."""
        output = "Already on 'main'"
        result = git.extract_branch_name(output)
        assert result == "main"
