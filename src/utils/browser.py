"""Safe browser integration for public web/Google dork searches.

This module only opens search URLs in the user's browser. It does not scrape
search engines, bypass rate limits, or attempt to access private data.
"""

from __future__ import annotations

import shlex
import subprocess
import webbrowser
from dataclasses import dataclass
from urllib.parse import quote_plus


@dataclass(frozen=True)
class BrowserResult:
    status: str
    action: str
    url: str
    note: str


class BrowserLauncher:
    """Open URLs with Firefox/xdg-open or Python's default browser."""

    def __init__(self, command: str = "firefox", search_engine: str = "google") -> None:
        self.command = command.strip() or "firefox"
        self.search_engine = search_engine.strip().lower() or "google"

    def search_url(self, query: str) -> str:
        q = quote_plus(query)
        if self.search_engine == "bing":
            return f"https://www.bing.com/search?q={q}"
        if self.search_engine == "duckduckgo":
            return f"https://duckduckgo.com/?q={q}"
        return f"https://www.google.com/search?q={q}"

    def open_search(self, query: str) -> BrowserResult:
        return self.open_url(self.search_url(query), action=f"search: {query}")

    def open_url(self, url: str, *, action: str = "open_url") -> BrowserResult:
        # Do not pass user content through shell=True. Split configured command safely.
        command_parts = shlex.split(self.command)
        if command_parts:
            try:
                subprocess.Popen(command_parts + [url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return BrowserResult("ok", action, url, f"Opened with {self.command}")
            except FileNotFoundError:
                pass
            except Exception as exc:  # pragma: no cover - OS/browser dependent
                return BrowserResult("fallback", action, url, f"Browser command failed: {exc}; trying default browser")

        webbrowser.open(url)
        return BrowserResult("ok", action, url, "Opened with default browser")
