"""Reverse OneBot v11 transport; the application owns the receive loop."""

from .client import NapcatClient, NapcatError

__all__ = ["NapcatClient", "NapcatError"]
