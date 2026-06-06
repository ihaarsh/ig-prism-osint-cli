"""Safe public-search dorks for Instagram profile research.

These dorks are intentionally limited to public pages and content discovery.
They do not include password reset flows, leaked credentials, private phone/email
lookup, or anything intended to bypass access controls.
"""

from __future__ import annotations

from urllib.parse import quote_plus


def profile_url(username: str) -> str:
    return f"https://www.instagram.com/{username.strip().lstrip('@')}/"


def safe_dork_templates(username: str) -> dict[str, str]:
    u = username.strip().lstrip("@")
    return {
        "profile_exact": f'site:instagram.com/{u} "{u}"',
        "profile_public_mentions": f'"@{u}" -site:instagram.com/accounts -site:instagram.com/explore',
        "posts": f'site:instagram.com/p/ "{u}"',
        "reels": f'site:instagram.com/reel/ "{u}"',
        "tagged_mentions": f'site:instagram.com "@{u}" "tagged"',
        "cached_public_web": f'"{u}" "instagram"',
        "images_public": f'"{u}" "instagram" "profile"',
    }


def hashtag_dork(tag: str) -> str:
    clean = tag.strip().lstrip("#")
    return f'site:instagram.com/explore/tags/{clean} OR "#{clean}"'


def mention_dork(handle: str) -> str:
    clean = handle.strip().lstrip("@")
    return f'"@{clean}" "instagram"'


def search_url(query: str, engine: str = "google") -> str:
    q = quote_plus(query)
    engine = engine.lower().strip()
    if engine == "bing":
        return f"https://www.bing.com/search?q={q}"
    if engine == "duckduckgo":
        return f"https://duckduckgo.com/?q={q}"
    return f"https://www.google.com/search?q={q}"
