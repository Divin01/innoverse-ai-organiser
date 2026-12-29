"""ASGI entry point for local development and the Vercel deployment."""

if __package__:
    from .mira.api import app
else:
    from mira.api import app

__all__ = ["app"]
