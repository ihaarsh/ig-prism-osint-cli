"""Command execution layer for IG Prism CLI."""

from __future__ import annotations

import copy
import logging
from collections import Counter
from difflib import get_close_matches
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from src.api.client import APIClient
from src.api.exceptions import APIError, ConfigurationError
from src.models.media import engagement_rate, filter_media, media_type, top_posts
from src.models.profile import first_valid_profile, normalize_profile_summary, pick_field, provider_error_message
from src.utils.browser import BrowserLauncher
from src.utils.config import ConfigurationManager
from src.utils.dorks import hashtag_dork, mention_dork, profile_url, safe_dork_templates
from src.utils.output import OutputManager
from src.utils.session import SessionManager
from src.utils.text import caption_from, extract_hashtags, extract_keywords, extract_mentions, flatten_texts
from src.utils.validators import looks_like_username

PROFILE_COMMANDS = {
    "info", "userid", "biography", "followers_count", "followings_count", "profile_pic", "verified_status",
}
MEDIA_COMMANDS = {
    "posts", "photos", "videos", "reels", "stories", "highlights", "albums", "mediatype", "captions", "photodes",
    "hashtags", "mentions", "keywords", "likes", "comments_preview", "top_posts", "engagement_rate",
}
NETWORK_COMMANDS = {"followers", "followings", "mutuals", "network_stats"}
TAG_COMMANDS = {"tagged", "wtagged", "tagged_users", "tagged_posts"}
DISCOVERY_COMMANDS = {"hashtag_search", "location_search", "trending_music", "trending_hashtags"}
COMMENT_COMMANDS = {"comments", "wcommented", "comment_help"}
DORK_COMMANDS = {
    "open_profile", "dorks", "dork_profile", "dork_username", "dork_posts", "dork_reels",
    "dork_hashtag", "dork_mentions", "dork_all", "browser_search", "set_browser",
}
UTILITY_COMMANDS = {"doctor", "feature_status", "last", "raw", "cache_clear", "where_saved", "version"}
EXPORT_COMMANDS = {"export_json", "export_csv", "export_excel"}

ALL_COMMANDS = sorted(
    PROFILE_COMMANDS | MEDIA_COMMANDS | NETWORK_COMMANDS | TAG_COMMANDS | DISCOVERY_COMMANDS |
    COMMENT_COMMANDS | DORK_COMMANDS | UTILITY_COMMANDS | EXPORT_COMMANDS
)

OUTPUT_CATEGORY = {
    **{cmd: "profile" for cmd in PROFILE_COMMANDS},
    **{cmd: "media" for cmd in MEDIA_COMMANDS},
    "captions": "captions",
    "photodes": "captions",
    "hashtags": "hashtags",
    "followers": "followers",
    "followings": "followings",
    "mutuals": "followers",
    "network_stats": "followers",
    **{cmd: "comments" for cmd in COMMENT_COMMANDS},
    **{cmd: "tagged" for cmd in TAG_COMMANDS},
    **{cmd: "exports" for cmd in DISCOVERY_COMMANDS | DORK_COMMANDS},
}

COMMAND_ALIASES = {
    "bio": "biography",
    "biogrphy": "biography",
    "biograpy": "biography",
    "user_id": "userid",
    "follower_count": "followers_count",
    "following_count": "followings_count",
    "post": "posts",
    "photo": "photos",
    "video": "videos",
    "reel": "reels",
    "tagged_post": "tagged_posts",
    "tagged_user": "tagged_users",
    "clear_cache": "cache_clear",
    "top": "top_posts",
    "commenters": "wcommented",
    "who_commented": "wcommented",
    "firefox": "open_profile",
    "open": "open_profile",
    "google": "dork_profile",
    "dork": "dorks",
    "save_path": "where_saved",
}

SAFE_VERSION = "IG Prism OSINT CLI v3.0"


class CommandHandler:
    """Maps shell commands to provider calls, post-processing, exports, and dork helpers."""

    def __init__(
        self,
        api_client: APIClient,
        session: SessionManager,
        output: OutputManager,
        config: ConfigurationManager,
        logger: logging.Logger | None = None,
    ) -> None:
        self.api_client = api_client
        self.session = session
        self.output = output
        self.config = config
        self.logger = logger or logging.getLogger("ig_prism")
        self.console = Console()
        self.browser = BrowserLauncher(
            command=str(config.get("browser.command", "firefox")),
            search_engine=str(config.get("browser.search_engine", "google")),
        )

    def normalize_command(self, command: str) -> str:
        command = command.strip().lower()
        return COMMAND_ALIASES.get(command, command)

    def suggestions(self, command: str) -> list[str]:
        return get_close_matches(command.strip().lower(), ALL_COMMANDS + list(COMMAND_ALIASES), n=4, cutoff=0.6)

    def execute(self, command: str, args: str = "") -> list[dict[str, Any]]:
        raw_command = command
        command = self.normalize_command(command)
        args = args.strip()

        if command not in ALL_COMMANDS:
            matches = self.suggestions(raw_command)
            hint = f" Did you mean: {', '.join(matches)}?" if matches else " Type help."
            raise ValueError(f"Unknown command: {raw_command}.{hint}")

        if command == "version":
            return self._simple_rows("version", [{"tool": SAFE_VERSION, "mode": "documented provider APIs + safe public browser dorks"}])
        if command == "doctor":
            return self._doctor()
        if command == "feature_status":
            return self._feature_status()
        if command == "last":
            return self._show_last()
        if command == "raw":
            return self._show_raw()
        if command == "cache_clear":
            self.session.clear_cache()
            self.console.print("[bold green]Cache cleared.[/bold green]")
            return []
        if command == "where_saved":
            return self._where_saved()
        if command in EXPORT_COMMANDS:
            return self._export(command)

        if command in DORK_COMMANDS:
            return self._dork_command(command, args)
        if command == "comment_help":
            return self._comment_help()
        if command == "network_stats":
            return self._network_stats()
        if command == "mutuals":
            return self._mutuals(args)

        if command in {"comments", "wcommented"} and not args:
            return self._comment_help()

        if command in {"trending_music", "trending_hashtags"}:
            # Many providers do not expose true global Instagram trends. Use search templates when configured,
            # otherwise show safe public-search fallbacks.
            if not self.config.get(f"commands.{command}"):
                return self._dork_command("browser_search", args or command.replace("_", " "))
            args = args or command.replace("trending_", "")

        raw = self._fetch_for_command(command, args)
        processed = self._post_process(command, raw)
        return self._save_and_render(command, processed)

    def _simple_rows(self, title: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        self.output.render_table(rows, title=title, max_rows=80)
        self.session.last_command = title
        self.session.last_rows = rows
        return rows

    def _save_and_render(self, command: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        category = OUTPUT_CATEGORY.get(command, "exports")
        paths = self.output.save_response(self.session.target_username, command, category, rows)
        self.session.put_cache(command, rows)
        self.session.last_command = command
        self.session.last_rows = rows
        self.output.render_table(rows, title=f"{command} → @{self.session.target_username}", max_rows=int(self.config.get("output.max_table_rows", 20)))
        if paths.get("json"):
            self.console.print(f"[dim]Saved: {paths['json']}[/dim]")
        return rows

    def _fetch_for_command(self, command: str, args: str) -> list[dict[str, Any]]:
        cache_key = self._cache_key_for(command, args)
        cached = self.session.get_cache(cache_key)
        if cached is not None:
            self.console.print(f"[dim]Using cached provider rows for {command}. Run cache_clear to refresh.[/dim]")
            return cached

        template_name = str(self.config.get(f"commands.{command}", "profile"))
        variants = self._build_payload_variants(template_name, args)
        if not variants:
            raise ConfigurationError(
                f"Command '{command}' needs a provider template. Add apify.templates.{template_name}.actor_id in config.yaml or run feature_status."
            )

        last_error: Exception | None = None
        with Progress(
            SpinnerColumn(style="bold magenta"),
            TextColumn(f"[bold cyan]Running {command}[/bold cyan] [dim]via {self.config.provider}...[/dim]"),
            transient=True,
            console=self.console,
        ) as progress:
            task = progress.add_task(command, total=None)
            for index, (actor_id, payload) in enumerate(variants, start=1):
                try:
                    rows = self.api_client.run_command(actor_id, payload)
                    self.session.put_cache(cache_key, rows)
                    self.output.save_response(self.session.target_username, f"raw_{command}", "raw", rows)
                    progress.update(task, completed=1)
                    if index > 1:
                        self.console.print(f"[yellow]Used fallback input variant #{index} for template '{template_name}'.[/yellow]")
                    return rows
                except APIError as exc:
                    last_error = exc
                    if self._is_retryable_schema_error(exc) and index < len(variants):
                        self.console.print(f"[dim]Input schema rejected variant #{index}; trying fallback...[/dim]")
                        continue
                    break

        raise last_error or APIError(f"Provider failed for command {command}")

    @staticmethod
    def _is_retryable_schema_error(exc: APIError) -> bool:
        body = (exc.body or str(exc)).lower()
        return exc.status_code in {400, 422} and any(token in body for token in ["invalid-input", "field input", "required", "schema", "must have"])

    def _cache_key_for(self, command: str, args: str) -> str:
        if command in PROFILE_COMMANDS or command == "network_stats":
            return "profile_raw"
        if command in MEDIA_COMMANDS:
            return "media_raw"
        if command in TAG_COMMANDS:
            return "tagged_raw"
        if command in COMMENT_COMMANDS:
            return f"comments_raw:{args}"
        return f"{command}:{args}"

    def _build_payload_variants(self, template_name: str, args: str) -> list[tuple[str, dict[str, Any]]]:
        template = self.config.get(f"apify.templates.{template_name}") or {}
        actor_id = str(template.get("actor_id") or "")
        if not actor_id:
            return []

        input_variants = template.get("variants") or [template.get("input") or {}]
        query = args or self.session.profile_url
        limit = str(self.config.get("apify.default_results_limit", 10))
        clean_tag = args.lstrip("#") if args else self.session.target_username
        context = {
            "target": self.session.target_username,
            "profile_url": self.session.profile_url,
            "query": query,
            "tag": clean_tag,
            "limit": limit,
        }
        variants: list[tuple[str, dict[str, Any]]] = []
        for payload_template in input_variants:
            payload = self._render_template(copy.deepcopy(payload_template), context)
            variants.append((actor_id, payload))
        return variants

    def _render_template(self, value: Any, context: dict[str, str]) -> Any:
        if isinstance(value, str):
            rendered = value.format(**context)
            if rendered.isdigit():
                return int(rendered)
            if rendered.lower() == "true":
                return True
            if rendered.lower() == "false":
                return False
            return rendered
        if isinstance(value, list):
            return [self._render_template(item, context) for item in value]
        if isinstance(value, dict):
            return {key: self._render_template(item, context) for key, item in value.items()}
        return value

    def _post_process(self, command: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not rows:
            return [{"status": "no_data", "command": command, "note": "Provider completed but returned zero rows. Try open_profile, check spelling, or test the Actor manually in Apify Console."}]

        err = provider_error_message(rows)
        if err:
            return [{"status": "provider_error", "command": command, "username": self.session.target_username, "note": err, "next": "Run raw, open_profile, or dork_profile to verify the public profile."}]

        if command == "info":
            return normalize_profile_summary(rows, self.session.target_username)
        if command in PROFILE_COMMANDS:
            return [pick_field(first_valid_profile(rows), command)]

        if command == "posts":
            return rows
        if command == "photos":
            return filter_media(rows, "photo") or [{"status": "no_data", "note": "No photo rows found in media response."}]
        if command == "videos":
            return filter_media(rows, "video") or [{"status": "no_data", "note": "No video rows found in media response."}]
        if command == "reels":
            return filter_media(rows, "reel") or [{"status": "no_data", "note": "No reel rows found in media response."}]
        if command == "albums":
            return filter_media(rows, "album") or [{"status": "no_data", "note": "No carousel/album rows found in media response."}]
        if command in {"stories", "highlights"}:
            return [{"status": "provider_dependent", "command": command, "note": "Stories/highlights usually require a specialized authorized provider. This CLI will not use Instagram passwords or bypasses."}]
        if command == "mediatype":
            counts = Counter(media_type(row) for row in rows)
            return [{"media_type": key, "count": val} for key, val in counts.most_common()]
        if command in {"captions", "photodes"}:
            return [{"url": row.get("url") or row.get("shortCode") or row.get("id"), "caption": caption_from(row)} for row in rows if caption_from(row)] or [{"status": "no_data", "note": "No captions/descriptions found."}]
        if command == "hashtags":
            return extract_hashtags(flatten_texts(rows)) or [{"status": "no_data", "note": "No hashtags found in returned captions."}]
        if command == "mentions":
            return extract_mentions(flatten_texts(rows)) or [{"status": "no_data", "note": "No mentions found in returned captions."}]
        if command == "keywords":
            return extract_keywords(flatten_texts(rows)) or [{"status": "no_data", "note": "No keywords found in returned captions."}]
        if command == "likes":
            return [{"url": row.get("url") or row.get("shortCode") or row.get("id"), "likesCount": row.get("likesCount") or row.get("likes"), "commentsCount": row.get("commentsCount") or row.get("comments")} for row in rows]
        if command == "comments_preview":
            return self._extract_comment_preview(rows)
        if command == "top_posts":
            return top_posts(rows)
        if command == "engagement_rate":
            return [engagement_rate(rows, followers_count=self._get_followers_count())]
        if command == "wcommented":
            return self._who_commented(rows)
        if command == "wtagged":
            return self._who_tagged(rows)
        if command == "tagged_users":
            return self._extract_tagged_users(rows)
        if command == "tagged_posts":
            return rows
        return rows

    def _get_followers_count(self) -> int | None:
        rows = self.session.get_cache("profile_raw")
        if rows is None:
            try:
                rows = self._fetch_for_command("info", "")
            except Exception:
                return None
        profile = first_valid_profile(rows)
        for key in ("followersCount", "followers", "followerCount"):
            if key in profile:
                try:
                    return int(profile[key])
                except (TypeError, ValueError):
                    return None
        return None

    def _network_stats(self) -> list[dict[str, Any]]:
        profile_rows = self._fetch_for_command("info", "")
        profile = first_valid_profile(profile_rows)
        if provider_error_message(profile_rows):
            rows = self._post_process("info", profile_rows)
            return self._save_and_render("network_stats", rows)
        row = {
            "status": "ok",
            "target": self.session.target_username,
            "followers_count": profile.get("followersCount") or profile.get("followers") or profile.get("followerCount"),
            "followings_count": profile.get("followsCount") or profile.get("followingCount") or profile.get("followings"),
            "posts_count": profile.get("postsCount") or profile.get("posts") or profile.get("mediaCount"),
            "verified": profile.get("verified") if "verified" in profile else profile.get("isVerified"),
            "private": profile.get("private") if "private" in profile else profile.get("isPrivate"),
            "note": "Full follower/following graph requires a configured provider Actor that returns lists, not just counts.",
        }
        return self._save_and_render("network_stats", [row])

    def _mutuals(self, args: str) -> list[dict[str, Any]]:
        followers = self.session.get_cache("followers")
        followings = self.session.get_cache("followings")
        if followers is None:
            followers = self.execute("followers", args)
        if followings is None:
            followings = self.execute("followings", args)
        follower_names = {self._username_from_row(row) for row in followers if isinstance(row, dict)}
        following_names = {self._username_from_row(row) for row in followings if isinstance(row, dict)}
        mutuals = sorted((follower_names & following_names) - {None})
        rows = [{"username": name} for name in mutuals] or [{"status": "no_data", "note": "No mutual usernames found from returned follower/following rows."}]
        return self._save_and_render("mutuals", rows)

    @staticmethod
    def _username_from_row(row: dict[str, Any]) -> str | None:
        for key in ("username", "userName", "ownerUsername", "handle", "name", "fullName"):
            value = row.get(key)
            if isinstance(value, str) and value.strip() and looks_like_username(value.split()[0]):
                return value.lower().lstrip("@")
        return None

    @staticmethod
    def _who_commented(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        names: list[str] = []
        for row in rows:
            for key in ("ownerUsername", "username", "userName", "author", "commentOwnerUsername", "owner.username"):
                value = row.get(key)
                if isinstance(value, str) and value.strip():
                    names.append(value.lower().lstrip("@"))
                    break
                if key == "owner.username" and isinstance(row.get("owner"), dict):
                    v = row["owner"].get("username")
                    if isinstance(v, str):
                        names.append(v.lower().lstrip("@"))
                        break
        return [{"username": name, "comments": count} for name, count in Counter(names).most_common()] or [{"status": "no_data", "note": "No commenter usernames found."}]

    @staticmethod
    def _extract_comment_preview(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        previews: list[dict[str, Any]] = []
        for row in rows:
            for key in ("latestComments", "comments", "previewComments"):
                val = row.get(key)
                if isinstance(val, list):
                    for item in val[:10]:
                        if isinstance(item, dict):
                            previews.append(item)
        return previews or [{"status": "no_data", "note": "No embedded comment preview found. Use comments <post_or_reel_url>."}]

    @staticmethod
    def _who_tagged(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        names: list[str] = []
        for row in rows:
            for key in ("ownerUsername", "username", "userName", "author"):
                value = row.get(key)
                if isinstance(value, str) and value.strip():
                    names.append(value.lower().lstrip("@"))
                    break
        return [{"username": name, "tagged_posts": count} for name, count in Counter(names).most_common()] or [{"status": "no_data", "note": "No usernames found in tagged rows."}]

    @staticmethod
    def _extract_tagged_users(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        names: list[str] = []
        for row in rows:
            for key in ("taggedUsers", "tagged_users", "mentions", "tagged"):
                value = row.get(key)
                if isinstance(value, list):
                    for item in value:
                        if isinstance(item, str):
                            names.append(item.lower().lstrip("@"))
                        elif isinstance(item, dict):
                            for name_key in ("username", "userName", "name"):
                                val = item.get(name_key)
                                if isinstance(val, str):
                                    names.append(val.lower().lstrip("@"))
                                    break
        return [{"username": name, "count": count} for name, count in Counter(names).most_common()] or [{"status": "no_data", "note": "No tagged users found in returned rows."}]

    def _comment_help(self) -> list[dict[str, Any]]:
        rows = [
            {"command": "comments <url>", "example": "comments https://www.instagram.com/p/SHORTCODE/", "what_it_does": "Fetches comments for one public post."},
            {"command": "comments <url>", "example": "comments https://www.instagram.com/reel/SHORTCODE/", "what_it_does": "Fetches comments for one public reel."},
            {"command": "wcommented <url>", "example": "wcommented https://www.instagram.com/p/SHORTCODE/", "what_it_does": "Shows commenter usernames and counts."},
            {"command": "comments_preview", "example": "posts then comments_preview", "what_it_does": "Extracts preview comments already embedded in post rows, if provider returned any."},
        ]
        return self._simple_rows("comment_help", rows)

    def _dork_command(self, command: str, args: str) -> list[dict[str, Any]]:
        target = self.session.target_username
        templates = safe_dork_templates(target)
        rows: list[dict[str, Any]] = []

        if command == "set_browser":
            if not args:
                rows = [{"status": "current", "browser_command": self.browser.command, "search_engine": self.browser.search_engine, "example": "set_browser firefox"}]
            else:
                self.browser = BrowserLauncher(args, self.browser.search_engine)
                rows = [{"status": "ok", "browser_command": args, "note": "Runtime only. For permanent setting, edit config.yaml browser.command."}]
            return self._simple_rows("set_browser", rows)

        if command == "open_profile":
            res = self.browser.open_url(profile_url(target), action=f"open_profile @{target}")
            return self._simple_rows("open_profile", [res.__dict__])

        if command == "dorks":
            rows = [{"name": name, "query": query, "url": self.browser.search_url(query)} for name, query in templates.items()]
            rows += [
                {"name": "hashtag", "query": "dork_hashtag skincare", "url": "opens search for public hashtag results"},
                {"name": "mentions", "query": "dork_mentions username", "url": "opens search for public mentions"},
                {"name": "browser_search", "query": "browser_search your query", "url": "opens your exact public web search"},
            ]
            return self._save_and_render("dorks", rows)

        if command == "dork_all":
            for name, query in templates.items():
                res = self.browser.open_search(query)
                rows.append({"name": name, **res.__dict__})
            return self._save_and_render("dork_all", rows)

        query_map = {
            "dork_profile": templates["profile_exact"],
            "dork_username": templates["profile_public_mentions"],
            "dork_posts": templates["posts"],
            "dork_reels": templates["reels"],
        }
        if command == "dork_hashtag":
            query = hashtag_dork(args or target)
        elif command == "dork_mentions":
            query = mention_dork(args or target)
        elif command == "browser_search":
            query = args or target
        else:
            query = query_map.get(command, templates["profile_exact"])

        res = self.browser.open_search(query)
        return self._save_and_render(command, [{"query": query, **res.__dict__}])

    def _doctor(self) -> list[dict[str, Any]]:
        key_ok = bool(self.config.api_key and not self.config.api_key.startswith("${") and not self.config.api_key.startswith("YOUR_"))
        rows = [
            {"check": "tool", "value": SAFE_VERSION, "status": "ok"},
            {"check": "provider", "value": self.config.provider, "status": "ok"},
            {"check": "api_host", "value": self.config.api_host, "status": "ok"},
            {"check": "api_key", "value": self.config.masked_key(), "status": "ok" if key_ok else "bad"},
            {"check": "target", "value": self.session.target_username, "status": "ok" if looks_like_username(self.session.target_username) else "check"},
            {"check": "browser", "value": self.browser.command, "status": "ok"},
            {"check": "output_dir", "value": str(self.output.ensure_target_dirs(self.session.target_username)), "status": "ok"},
        ]
        return self._simple_rows("doctor", rows)

    def _feature_status(self) -> list[dict[str, Any]]:
        rows = []
        for command in ALL_COMMANDS:
            if command in UTILITY_COMMANDS or command in EXPORT_COMMANDS or command in DORK_COMMANDS or command == "comment_help":
                rows.append({"command": command, "type": "local", "actor_or_endpoint": "", "status": "local"})
                continue
            template_name = self.config.get(f"commands.{command}")
            actor = self.config.get(f"apify.templates.{template_name}.actor_id") if template_name else None
            rows.append({"command": command, "template": template_name, "actor_or_endpoint": actor or "", "status": "configured" if actor else "not_configured"})
        return self._simple_rows("feature_status", rows)

    def _show_last(self) -> list[dict[str, Any]]:
        rows = self.session.last_rows or [{"status": "empty", "note": "No command result in memory yet."}]
        self.output.render_table(rows, title=f"last → {self.session.last_command or 'none'}")
        return rows

    def _show_raw(self) -> list[dict[str, Any]]:
        raw_keys = [key for key in self.session.cache.keys() if key.endswith("_raw") or "_raw:" in key]
        if not raw_keys:
            rows = [{"status": "empty", "note": "No raw provider response cached yet. Run info/posts/tagged first."}]
        else:
            key = raw_keys[-1]
            rows = self.session.cache[key]
        self.output.render_table(rows, title="raw provider rows", max_rows=10)
        return rows

    def _where_saved(self) -> list[dict[str, Any]]:
        root = self.output.ensure_target_dirs(self.session.target_username)
        rows = [{"folder": str(root), "note": "JSON/CSV files are autosaved here by command category."}]
        return self._simple_rows("where_saved", rows)

    def _export(self, command: str) -> list[dict[str, Any]]:
        fmt = {"export_json": "json", "export_csv": "csv", "export_excel": "xlsx"}[command]
        rows = self.session.last_rows or []
        if not rows:
            result = [{"status": "empty", "note": "Run a data command first, then export."}]
            self.output.render_table(result, title=command)
            return result
        path = self.output.save_export(self.session.target_username, self.session.last_command or "last", rows, fmt)
        result = [{"status": "ok", "format": fmt, "path": str(path)}]
        self.output.render_table(result, title=command)
        return result


def command_groups() -> dict[str, list[str]]:
    return {
        "Profile Intelligence": sorted(PROFILE_COMMANDS),
        "Content + Text": sorted(MEDIA_COMMANDS),
        "Comments": sorted(COMMENT_COMMANDS),
        "Tags": sorted(TAG_COMMANDS),
        "Network": sorted(NETWORK_COMMANDS),
        "Discovery": sorted(DISCOVERY_COMMANDS),
        "Safe Public Dorks + Firefox": sorted(DORK_COMMANDS),
        "Utility": sorted(UTILITY_COMMANDS),
        "Export": sorted(EXPORT_COMMANDS),
    }
