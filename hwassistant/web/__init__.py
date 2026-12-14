"""Local-only FastAPI backend for the Hardware Assistant Inspector UI."""

from hwassistant.web.api import app, create_app

__all__ = ["app", "create_app"]
