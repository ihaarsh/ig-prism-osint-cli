"""Text extraction helpers for captions, mentions, hashtags, and keywords."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

HASHTAG_RE = re.compile(r"(?<!\w)#([A-Za-z0-9_]+)")
MENTION_RE = re.compile(r"(?<!\w)@([A-Za-z0-9._]+)")
WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9_]{2,}")
STOP_WORDS = {
    "the", "and", "for", "you", "your", "with", "this", "that", "from", "are", "was", "were", "have", "has",
    "had", "not", "but", "our", "out", "all", "new", "get", "can", "will", "just", "more", "about", "into",
    "instagram", "https", "www", "com",
}


def caption_from(item: dict[str, Any]) -> str:
    for key in ("caption", "description", "text", "alt", "title"):
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def flatten_texts(rows: list[dict[str, Any]]) -> str:
    chunks = []
    for row in rows:
        text = caption_from(row)
        if text:
            chunks.append(text)
    return "\n".join(chunks)


def extract_hashtags(text: str) -> list[dict[str, Any]]:
    counts = Counter(tag.lower() for tag in HASHTAG_RE.findall(text or ""))
    return [{"hashtag": f"#{tag}", "count": count} for tag, count in counts.most_common()]


def extract_mentions(text: str) -> list[dict[str, Any]]:
    counts = Counter(name.lower() for name in MENTION_RE.findall(text or ""))
    return [{"username": name, "count": count} for name, count in counts.most_common()]


def extract_keywords(text: str, limit: int = 50) -> list[dict[str, Any]]:
    words = [w.lower() for w in WORD_RE.findall(text or "")]
    counts = Counter(w for w in words if w not in STOP_WORDS and len(w) >= 3)
    return [{"keyword": word, "count": count} for word, count in counts.most_common(limit)]
