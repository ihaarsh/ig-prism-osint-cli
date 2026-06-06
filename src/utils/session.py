"""State kept during one interactive CLI session."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from src.utils.validators import normalize_username, profile_url


@dataclass
class SessionManager:
    target_username: str
    cache: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    last_command: str | None = None
    last_rows: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.target_username = normalize_username(self.target_username)

    @property
    def profile_url(self) -> str:
        return profile_url(self.target_username)

    def set_target(self, username: str) -> None:
        self.target_username = normalize_username(username)
        self.cache.clear()
        self.last_command = None
        self.last_rows = []

    def put_cache(self, key: str, rows: list[dict[str, Any]]) -> None:
        self.cache[key] = rows
        self.last_command = key
        self.last_rows = rows

    def get_cache(self, key: str) -> list[dict[str, Any]] | None:
        return self.cache.get(key)

    def clear_cache(self) -> None:
        self.cache.clear()
        self.last_command = None
        self.last_rows = []
