"""Allow ``python -m copyqng`` as an application entry-point.

This module is intentionally minimal; all initialisation logic lives in
:func:`copyqng.app.main.run`.
"""

from __future__ import annotations

from copyqng.app.main import run

if __name__ == "__main__":
    run()
