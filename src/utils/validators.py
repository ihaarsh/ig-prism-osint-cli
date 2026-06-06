"""Input normalization helpers."""

from __future__ import annotations

import re

USERNAME_RE = re.compile(r"^[A-Za-z0-9._]{1,30}$")


def normalize_username(value: str) -> str:
    value = value.strip().lstrip("@").rstrip("/")
    if value.startswith("https://") or value.startswith("http://"):
        parts = [p for p in value.split("/") if p]
        # https://www.instagram.com/<username>/
        value = parts[-1] if parts else value
    return value.strip().lstrip("@")


def profile_url(username: str) -> str:
    return f"https://www.instagram.com/{normalize_username(username)}/"


def looks_like_username(username: str) -> bool:
    return bool(USERNAME_RE.match(normalize_username(username)))
