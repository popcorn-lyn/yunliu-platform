"""Backward-compatible ASGI entrypoint.

Keep `uvicorn main:app` working for existing Dify workflows and demo scripts.
The application implementation lives in `zhifutong.app`.
"""

from zhifutong.app import app

__all__ = ["app"]
