"""Offline domain API for issue-driven engineering tasks."""

from .store import Conflict, TaskStore

__all__ = ["TaskStore", "Conflict"]
