"""Session-scoped hardware tool result cache with static/dynamic TTLs."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass

from hwassistant.tools.base import ToolEnvelope


@dataclass
class CacheEntry:
    tool: str
    args: dict[str, str]
    envelope: ToolEnvelope
    stored_at: float
    ttl_seconds: float

    def is_expired(self, now: float) -> bool:
        return (now - self.stored_at) > self.ttl_seconds


class ToolResultCache:
    """Caches static hardware facts for the session and dynamic readings briefly."""

    def __init__(
        self,
        *,
        static_ttl_seconds: float = 3600.0,
        dynamic_ttl_seconds: float = 15.0,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.static_ttl_seconds = float(static_ttl_seconds)
        self.dynamic_ttl_seconds = float(dynamic_ttl_seconds)
        self._clock = clock or time.monotonic
        self._store: dict[str, CacheEntry] = {}
        self.last_tools_used: list[str] = []

    @staticmethod
    def _make_key(tool_name: str, args: dict[str, str]) -> str:
        return f"{tool_name}:{json.dumps(args, sort_keys=True)}"

    def get(self, tool_name: str, args: dict[str, str]) -> ToolEnvelope | None:
        key = self._make_key(tool_name, args)
        entry = self._store.get(key)
        if entry is None:
            return None
        if entry.is_expired(self._clock()):
            self._store.pop(key, None)
            return None
        return entry.envelope

    def put(
        self,
        tool_name: str,
        args: dict[str, str],
        envelope: ToolEnvelope,
        *,
        cache_class: str = "static",
    ) -> None:
        ttl = (
            self.dynamic_ttl_seconds
            if cache_class == "dynamic"
            else self.static_ttl_seconds
        )
        key = self._make_key(tool_name, args)
        self._store[key] = CacheEntry(
            tool=tool_name,
            args=dict(args),
            envelope=envelope,
            stored_at=self._clock(),
            ttl_seconds=ttl,
        )

    def recent_envelopes(self) -> list[ToolEnvelope]:
        """Return non-expired envelopes for the most recently used tools."""
        now = self._clock()
        out: list[ToolEnvelope] = []
        for entry in self._store.values():
            if not entry.is_expired(now):
                out.append(entry.envelope)
        return out

    def clear(self) -> None:
        self._store.clear()
        self.last_tools_used.clear()
