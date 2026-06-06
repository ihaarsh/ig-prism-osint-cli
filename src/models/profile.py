"""Profile row normalization and field extraction."""

from __future__ import annotations

from typing import Any

PROFILE_FIELD_ALIASES = {
    "userid": ["id", "userId", "user_id", "pk", "ownerId", "owner.id", "profileId", "instagramId"],
    "biography": ["biography", "bio", "biographyWithEntities", "description", "about", "profile.biography"],
    "followers_count": ["followersCount", "followers", "followerCount", "edge_followed_by.count", "profile.followersCount"],
    "followings_count": ["followsCount", "followingCount", "followings", "following", "edge_follow.count", "profile.followsCount"],
    "profile_pic": ["profilePicUrlHD", "profilePicUrl", "profile_pic_url_hd", "profile_pic_url", "avatar", "image", "profilePicUrlHd"],
    "verified_status": ["verified", "isVerified", "is_verified"],
}

ERROR_KEYS = ("error", "errorDescription", "errorMessage", "message")


def nested_get(row: dict[str, Any], dotted_key: str) -> Any:
    cur: Any = row
    for part in dotted_key.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def is_error_row(row: dict[str, Any]) -> bool:
    status = str(row.get("status") or "").lower()
    return bool(any(row.get(k) for k in ERROR_KEYS) or status in {"error", "failed", "not_found"})


def provider_error_message(rows: list[dict[str, Any]]) -> str | None:
    for row in rows:
        if is_error_row(row):
            err = row.get("error") or row.get("status") or "provider_error"
            desc = row.get("errorDescription") or row.get("errorMessage") or row.get("message") or "No details returned"
            return f"{err}: {desc}"
    return None


def first_valid_profile(rows: list[dict[str, Any]]) -> dict[str, Any]:
    for row in rows:
        if not is_error_row(row):
            return row
    return rows[0] if rows else {}


def pick_any(row: dict[str, Any], aliases: list[str]) -> Any:
    for key in aliases:
        val = nested_get(row, key)
        if val is not None and val != "":
            return val
    return None


def pick_field(profile: dict[str, Any], command: str) -> dict[str, Any]:
    if is_error_row(profile):
        return {"status": "provider_error", command: None, "note": provider_error_message([profile]) or "Provider returned an error row"}
    aliases = PROFILE_FIELD_ALIASES.get(command, [])
    value = pick_any(profile, aliases)
    if value is not None and value != "":
        return {"status": "ok", command: command, "value": value}
    return {"status": "missing_field", "command": command, "value": None, "note": f"No matching field found. Tried: {aliases}. Run raw to inspect provider fields."}


def normalize_profile_summary(rows: list[dict[str, Any]], target: str) -> list[dict[str, Any]]:
    if not rows:
        return [{"status": "no_data", "username": target, "note": "Provider returned no profile rows."}]
    err = provider_error_message(rows)
    if err:
        return [{"status": "provider_error", "username": target, "note": err, "fix": "Check spelling/private/deleted profile, then run open_profile or dork_profile."}]
    p = first_valid_profile(rows)
    return [{
        "status": "ok",
        "username": p.get("username") or p.get("input") or target,
        "fullName": p.get("fullName") or p.get("full_name") or p.get("name"),
        "id": pick_any(p, PROFILE_FIELD_ALIASES["userid"]),
        "biography": pick_any(p, PROFILE_FIELD_ALIASES["biography"]),
        "followersCount": pick_any(p, PROFILE_FIELD_ALIASES["followers_count"]),
        "followsCount": pick_any(p, PROFILE_FIELD_ALIASES["followings_count"]),
        "postsCount": p.get("postsCount") or p.get("posts") or p.get("mediaCount"),
        "verified": p.get("verified") if "verified" in p else p.get("isVerified"),
        "private": p.get("private") if "private" in p else p.get("isPrivate"),
        "profilePicUrl": pick_any(p, PROFILE_FIELD_ALIASES["profile_pic"]),
        "url": p.get("url") or p.get("profileUrl") or f"https://www.instagram.com/{target}/",
    }]
