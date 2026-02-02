"""Developer-tools sub-package for CopyQ-NG."""

from copyqng.ui.developer.syntax_highlight import SyntaxHighlightWidget
from copyqng.ui.developer.json_tree import DataTreeWidget
from copyqng.ui.developer.regex_tester import RegexTesterWidget
from copyqng.ui.developer.diff_viewer import DiffViewer

__all__ = [
    "SyntaxHighlightWidget",
    "DataTreeWidget",
    "RegexTesterWidget",
    "DiffViewer",
]
