"""ASGI entry point for the repository and for a standalone Vercel Python deployment."""

if __package__:
    from .mira.api import app
else:
    from mira.api import app

__all__ = ["app"]
