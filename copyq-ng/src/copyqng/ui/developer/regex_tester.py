"""Interactive regex testing tool.

The user enters a regular expression at the top, a test string in the
middle, and hits "Test" (or presses Enter in the pattern field).  All
matches are highlighted in the test-string pane and the captured groups
are listed in a results area below.
"""

from __future__ import annotations

import re
from typing import List

from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QTextEdit,
    QPushButton,
    QGroupBox,
    QFormLayout,
    QCheckBox,
)
from PyQt6.QtCore import Qt, pyqtSlot
from PyQt6.QtGui import QTextCharFormat, QColor, QTextCursor
import structlog

logger = structlog.get_logger(__name__)

# Highlight colours
_MATCH_BG = QColor("#89b4fa")       # accent blue – full match
_MATCH_BG_DIM = QColor("#585b70")   # dimmer – overlapping / secondary matches
_GROUP_BG = QColor("#f9e2af")       # warm yellow – named / numbered groups


class RegexTesterWidget(QWidget):
    """Regex pattern input, test text, live-highlighting, and groups display.

    Layout (top to bottom):
        1. Pattern row: QLineEdit + flag checkboxes (i, m, s)
        2. Test-string pane (QPlainTextEdit)
        3. Bottom row:
            - Left:  match-count label
            - Right: Test button
        4. Results group: HTML-based groups display
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        # Widget references
        self._pattern_input: QLineEdit | None = None
        self._flag_i: QCheckBox | None = None
        self._flag_m: QCheckBox | None = None
        self._flag_s: QCheckBox | None = None
        self._test_input: QPlainTextEdit | None = None
        self._match_count_label: QLabel | None = None
        self._results_edit: QTextEdit | None = None
        self._setup_ui()
        logger.info("RegexTesterWidget initialised")

    # ------------------------------------------------------------------
    # layout
    # ------------------------------------------------------------------

    def _setup_ui(self) -> None:
        """Build the full widget layout."""
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(8)

        # --- Pattern row ------------------------------------------------
        pattern_group = QGroupBox("Pattern")
        pattern_layout = QHBoxLayout()
        pattern_layout.setSpacing(8)
        pattern_layout.setContentsMargins(8, 8, 8, 8)

        self._pattern_input = QLineEdit(self)
        self._pattern_input.setPlaceholderText("Enter regex pattern…")
        self._pattern_input.returnPressed.connect(self.test_regex)
        pattern_layout.addWidget(self._pattern_input)

        # Flag checkboxes
        self._flag_i = QCheckBox("i", self)
        self._flag_i.setToolTip("IGNORECASE")
        pattern_layout.addWidget(self._flag_i)

        self._flag_m = QCheckBox("m", self)
        self._flag_m.setToolTip("MULTILINE")
        pattern_layout.addWidget(self._flag_m)

        self._flag_s = QCheckBox("s", self)
        self._flag_s.setToolTip("DOTALL")
        pattern_layout.addWidget(self._flag_s)

        pattern_group.setLayout(pattern_layout)
        root.addWidget(pattern_group)

        # --- Test-string pane -------------------------------------------
        test_group = QGroupBox("Test String")
        test_layout = QVBoxLayout()
        test_layout.setContentsMargins(8, 8, 8, 8)

        self._test_input = QPlainTextEdit(self)
        self._test_input.setPlaceholderText("Paste or type test text here…")
        self._test_input.setMinimumHeight(140)
        test_layout.addWidget(self._test_input)

        test_group.setLayout(test_layout)
        root.addWidget(test_group)

        # --- Bottom row: count label + button ---------------------------
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(12)
        bottom_row.setContentsMargins(0, 0, 0, 0)

        self._match_count_label = QLabel("No matches.", self)
        self._match_count_label.setObjectName("muted")
        bottom_row.addWidget(self._match_count_label)
        bottom_row.addStretch()

        btn_test = QPushButton("Test", self)
        btn_test.clicked.connect(self.test_regex)
        bottom_row.addWidget(btn_test)

        btn_clear = QPushButton("Clear", self)
        btn_clear.clicked.connect(self._clear_all)
        bottom_row.addWidget(btn_clear)

        root.addLayout(bottom_row)

        # --- Results (groups) group -------------------------------------
        results_group = QGroupBox("Groups")
        results_layout = QVBoxLayout()
        results_layout.setContentsMargins(8, 8, 8, 8)

        self._results_edit = QTextEdit(self)
        self._results_edit.setReadOnly(True)
        self._results_edit.setMinimumHeight(100)
        results_layout.addWidget(self._results_edit)

        results_group.setLayout(results_layout)
        root.addWidget(results_group)

    # ------------------------------------------------------------------
    # public slot
    # ------------------------------------------------------------------

    @pyqtSlot()
    def test_regex(self) -> None:
        """Run the regex against the test string, highlight matches, and
        populate the groups display."""
        if self._pattern_input is None or self._test_input is None:
            return

        pattern: str = self._pattern_input.text()
        text: str = self._test_input.toPlainText()

        if not pattern:
            self._set_count("Pattern is empty.")
            self._clear_highlights()
            self._clear_results()
            return

        # --- Build flags ------------------------------------------------
        flags: re.RegexFlag = re.RegexFlag(0)
        if self._flag_i and self._flag_i.isChecked():
            flags |= re.IGNORECASE
        if self._flag_m and self._flag_m.isChecked():
            flags |= re.MULTILINE
        if self._flag_s and self._flag_s.isChecked():
            flags |= re.DOTALL

        # --- Compile & match --------------------------------------------
        try:
            compiled = re.compile(pattern, flags)
        except re.error as exc:
            self._set_count(f"Regex error: {exc}")
            self._clear_highlights()
            self._clear_results()
            logger.debug("RegexTesterWidget: invalid pattern", error=str(exc))
            return

        matches: List[re.Match[str]] = list(compiled.finditer(text))

        # --- Update count label -----------------------------------------
        self._set_count(f"{len(matches)} match{'es' if len(matches) != 1 else ''} found.")

        # --- Highlight matches in the QPlainTextEdit --------------------
        self._apply_highlights(matches)

        # --- Populate groups display ------------------------------------
        self._show_groups(matches, compiled)

        logger.debug("RegexTesterWidget.test_regex", matches=len(matches))

    # ------------------------------------------------------------------
    # highlighting
    # ------------------------------------------------------------------

    def _clear_highlights(self) -> None:
        """Remove all highlighting from the test-string pane."""
        if self._test_input is None:
            return
        cursor = self._test_input.textCursor()
        cursor.select(QTextCursor.SelectionType.Document)
        fmt = QTextCharFormat()
        fmt.setBackground(QColor("transparent"))
        cursor.setCharFormat(fmt)
        cursor.clearSelection()
        self._test_input.setTextCursor(cursor)

    def _apply_highlights(self, matches: list[re.Match[str]]) -> None:
        """Highlight every match span in the test-string pane."""
        if self._test_input is None:
            return
        # First clear
        self._clear_highlights()

        doc = self._test_input.document()
        cursor = QTextCursor(doc)

        fmt = QTextCharFormat()
        fmt.setBackground(_MATCH_BG)
        fmt.setForeground(QColor("#1e1e2e"))  # dark text on bright bg

        for match in matches:
            cursor.setPosition(match.start())
            cursor.setPosition(match.end(), QTextCursor.MoveOperation.KeepAnchor)
            cursor.setCharFormat(fmt)

        # Move cursor to end so the view does not jump
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self._test_input.setTextCursor(cursor)

    # ------------------------------------------------------------------
    # groups display
    # ------------------------------------------------------------------

    def _clear_results(self) -> None:
        """Clear the results HTML pane."""
        if self._results_edit:
            self._results_edit.clear()

    def _show_groups(self, matches: list[re.Match[str]], compiled: re.Pattern[str]) -> None:
        """Render captured groups as a formatted HTML table."""
        if self._results_edit is None:
            return

        if not matches:
            self._results_edit.setHtml(
                '<p style="color:#a6adc8; font-style:italic;">No matches – no groups to show.</p>'
            )
            return

        # Column headers: group 0 (full match), then named / numbered groups
        group_names: list[str | int] = [0]  # always show full match
        num_groups = compiled.groups
        named = compiled.groupindex  # name -> number

        # Build reverse map: number -> name
        num_to_name: dict[int, str] = {v: k for k, v in named.items()}
        for i in range(1, num_groups + 1):
            group_names.append(num_to_name.get(i, i))

        # Build table rows
        rows_html = ""
        for match_idx, match in enumerate(matches[:50]):  # cap at 50 matches
            cells = ""
            for gid in group_names:
                val = match.group(gid) if isinstance(gid, int) else match.group(gid)
                if val is None:
                    val = "<em style=\"color:#f38ba8;\">None</em>"
                else:
                    val = _html_escape(val).replace("\n", "<br>")
                cells += f'<td style="padding:4px 8px; border:1px solid #45475a;">{val}</td>'
            rows_html += f"<tr>{cells}</tr>"

        # Header row
        headers = ""
        for gid in group_names:
            label = "Match" if gid == 0 else (f"Group &quot;{gid}&quot;" if isinstance(gid, str) else f"Group {gid}")
            headers += (
                f'<th style="padding:4px 8px; border:1px solid #45475a; '
                f'background:#313244; color:#89b4fa; font-weight:600;">{label}</th>'
            )

        html = (
            '<table style="border-collapse:collapse; width:100%; font-size:13px; color:#cdd6f4;">'
            f"<thead><tr>{headers}</tr></thead>"
            f"<tbody>{rows_html}</tbody>"
            "</table>"
        )
        self._results_edit.setHtml(html)

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------

    def _set_count(self, text: str) -> None:
        """Update the match-count label."""
        if self._match_count_label:
            self._match_count_label.setText(text)

    def _clear_all(self) -> None:
        """Reset all inputs and outputs."""
        if self._pattern_input:
            self._pattern_input.clear()
        if self._test_input:
            self._test_input.clear()
        self._clear_highlights()
        self._clear_results()
        self._set_count("No matches.")


def _html_escape(text: str) -> str:
    """Minimal HTML escaping."""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )
