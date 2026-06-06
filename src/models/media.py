"""Media analytics helpers."""

from __future__ import annotations

from typing import Any


def _to_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def media_type(item: dict[str, Any]) -> str:
    raw = str(item.get("type") or item.get("mediaType") or item.get("productType") or item.get("__typename") or "").lower()
    url = str(item.get("url") or item.get("displayUrl") or item.get("videoUrl") or item.get("inputUrl") or "").lower()
    if "reel" in raw or "/reel/" in url or item.get("isReel"):
        return "reel"
    if "video" in raw or item.get("videoUrl") or item.get("videoViewCount"):
        return "video"
    if "sidecar" in raw or "album" in raw or "carousel" in raw or item.get("images") or item.get("childPosts"):
        return "album"
    if "image" in raw or "photo" in raw or item.get("displayUrl") or item.get("imageUrl"):
        return "photo"
    return raw or "unknown"


def filter_media(items: list[dict[str, Any]], wanted: str) -> list[dict[str, Any]]:
    return [row for row in items if media_type(row) == wanted]


def top_posts(items: list[dict[str, Any]], limit: int = 10) -> list[dict[str, Any]]:
    def score(row: dict[str, Any]) -> int:
        return _to_int(row.get("likesCount") or row.get("likes")) + 2 * _to_int(row.get("commentsCount") or row.get("comments")) + _to_int(row.get("videoViewCount") or row.get("views")) // 100
    rows = sorted(items, key=score, reverse=True)[:limit]
    for row in rows:
        row.setdefault("score", score(row))
    return rows


def engagement_rate(items: list[dict[str, Any]], followers_count: int | None = None) -> dict[str, Any]:
    if not items:
        return {"status": "no_data", "posts": 0, "engagement_rate_percent": None}
    likes = sum(_to_int(row.get("likesCount") or row.get("likes")) for row in items)
    comments = sum(_to_int(row.get("commentsCount") or row.get("comments")) for row in items)
    avg = (likes + comments) / len(items)
    rate = (avg / followers_count * 100) if followers_count else None
    return {
        "status": "ok",
        "posts": len(items),
        "total_likes": likes,
        "total_comments": comments,
        "avg_engagement_per_post": round(avg, 2),
        "followers_count_used": followers_count,
        "engagement_rate_percent": round(rate, 4) if rate is not None else None,
        "note": None if followers_count else "followers_count unavailable, so percentage could not be calculated",
    }
