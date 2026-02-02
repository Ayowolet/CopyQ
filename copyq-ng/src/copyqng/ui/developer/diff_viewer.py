"""Side-by-side diff viewer for comparing two text blocks.

Uses ``difflib.SequenceMatcher`` to compute the diff, then applies
per-line background colours:
    - green  (#a6e3a1 / #34c759) for lines present only in *modified*
    - red    (#f38ba8 / #ff3b30) for lines present only in *original*
    - white  (transparent)       for context (identical) lines
"""

from __future__ import annotations

import difflib

from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPlainTextEdit,
    QLabel,
    QSplitter,
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCharFormat, QColor, QTextCursor, QTextBlockFormat
import structlog

logger = structlog.get_logger(__name__)

# Palette colours
_REMOVED_BG = QColor("#3d1f1f")      # dark red tint  (dark theme)
_ADDED_BG = QColor("#1f3d1f")        # dark green tint (dark theme)
_CHANGED_BG_LEFT = QColor("#4a2020") # slightly brighter red for intra-line
_CHANGED_BG_RIGHT = QColor("#204a20")


class DiffViewer(QWidget):
    """Side-by-side diff widget.

    Call :py:meth:`set_texts` with the original and modified strings.
    Each pane is a read-only QPlainTextEdit; added and removed lines are
    highlighted with distinct background colours.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._left_edit: QPlainTextEdit | None = None
        self._right_edit: QPlainTextEdit | None = None
        self._setup_ui()
        logger.info("DiffViewer initialised")

    # ------------------------------------------------------------------
    # layout
    # ------------------------------------------------------------------

    def _setup_ui(self) -> None:
        """Horizontal splitter with labelled left / right panes."""
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(4)

        # --- Label row --------------------------------------------------
        label_row = QHBoxLayout()
        label_row.setSpacing(0)
        label_row.setContentsMargins(0, 0, 0, 0)

        left_label = QLabel("Original")
        left_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        left_label.setObjectName("muted")
        label_row.addWidget(left_label, stretch=1)

        right_label = QLabel("Modified")
        right_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        right_label.setObjectName("muted")
        label_row.addWidget(right_label, stretch=1)

        root.addLayout(label_row)

        # --- Splitter ---------------------------------------------------
        splitter = QSplitter(Qt.Orientation.Horizontal, self)
        splitter.setHandleWidth(6)

        self._left_edit = QPlainTextEdit(self)
        self._left_edit.setReadOnly(True)
        self._left_edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        splitter.addWidget(self._left_edit)

        self._right_edit = QPlainTextEdit(self)
        self._right_edit.setReadOnly(True)
        self._right_edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        splitter.addWidget(self._right_edit)

        # Give each pane equal initial width
        splitter.setSizes([1, 1])

        root.addWidget(splitter)

    # ------------------------------------------------------------------
    # public API
    # ------------------------------------------------------------------

    def set_texts(self, original: str, modified: str) -> None:
        """Compute a line-level diff and display with highlighting.

        Parameters
        ----------
        original
            The "before" text (left pane).
        modified
            The "after" text (right pane).
        """
        if self._left_edit is None or self._right_edit is None:
            return

        left_lines = original.splitlines(keepends=True)
        right_lines = modified.splitlines(keepends=True)

        # Compute opcodes via SequenceMatcher
        sm = difflib.SequenceMatcher(None, left_lines, right_lines)
        opcodes = sm.get_opcodes()

        # We will build the two panes in parallel.  Each pane gets the
        # same number of visual lines so that corresponding regions line up.
        left_segments: list[tuple[str, QColor | None]] = []  # (text, bg or None)
        right_segments: list[tuple[str, QColor | None]] = []

        for tag, i1, i2, j1, j2 in opcodes:
            left_chunk = left_lines[i1:i2]
            right_chunk = right_lines[j1:j2]

            if tag == "equal":
                for line in left_chunk:
                    left_segments.append((line, None))
                for line in right_chunk:
                    right_segments.append((line, None))

            elif tag == "replace":
                # Show both sides; pad the shorter one with blank lines
                max_len = max(len(left_chunk), len(right_chunk))
                for idx in range(max_len):
                    l_text = left_chunk[idx] if idx < len(left_chunk) else "\n"
                    r_text = right_chunk[idx] if idx < len(right_chunk) else "\n"
                    left_segments.append((l_text, _REMOVED_BG))
                    right_segments.append((r_text, _ADDED_BG))

            elif tag == "delete":
                # Lines only in original
                for line in left_chunk:
                    left_segments.append((line, _REMOVED_BG))
                    right_segments.append(("\n", _REMOVED_BG))  # placeholder

            elif tag == "insert":
                # Lines only in modified
                for line in right_chunk:
                    right_segments.append((line, _ADDED_BG))
                    left_segments.append(("\n", _ADDED_BG))  # placeholder

        # Render into the text edits
        self._render_pane(self._left_edit, left_segments)
        self._render_pane(self._right_edit, right_segments)

        logger.debug(
            "DiffViewer.set_texts",
            original_lines=len(left_lines),
            modified_lines=len(right_lines),
            opcodes=len(opcodes),
        )

    def clear(self) -> None:
        """Clear both panes."""
        if self._left_edit:
            self._left_edit.clear()
        if self._right_edit:
            self._right_edit.clear()

    # ------------------------------------------------------------------
    # rendering helper
    # ------------------------------------------------------------------

    @staticmethod
    def _render_pane(
        edit: QPlainTextEdit, segments: list[tuple[str, QColor | None]]
    ) -> None:
        """Fill *edit* with *segments*, applying background colours.

        Each segment is ``(text, background_colour_or_None)``.  The method
        builds the document block-by-block so that each line can have its
        own background.
        """
        edit.clear()
        cursor = edit.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.Start)

        for idx, (text, bg) in enumerate(segments):
            block_fmt = QTextBlockFormat()
            if bg is not None:
                block_fmt.setBackground(bg)

            char_fmt = QTextCharFormat()
            # Keep foreground neutral (inherited from stylesheet)

            if idx > 0:
                cursor.insertBlock(block_fmt, char_fmt)
            else:
                cursor.setBlockFormat(block_fmt)

            # Strip the trailing newline that splitlines(keepends=True) adds
            line_text = text.rstrip("\n").rstrip("\r")
            cursor.insertText(line_text, char_fmt)

        edit.setTextCursor(cursor)
