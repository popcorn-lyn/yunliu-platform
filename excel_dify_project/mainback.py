"""Legacy compatibility entrypoint.

`mainback.py` used to contain an older standalone API implementation. It now
re-exports the hardened application to avoid accidentally running stale routes.
"""

from zhifutong.app import app

__all__ = ["app"]

