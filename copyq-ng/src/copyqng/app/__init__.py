"""Application-level configuration, dependency injection, and lifecycle helpers.

Public re-exports
-----------------
* :class:`AppSettings`  -- the root configuration object.
* :class:`Container`    -- the dependency-injector IoC container.
"""

from __future__ import annotations

from copyqng.app.container import Container
from copyqng.app.settings import AppSettings

__all__: list[str] = ["AppSettings", "Container"]
