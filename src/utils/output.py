"""Output persistence and rich terminal rendering."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from rich.console import Console
from rich.table import Table


def _safe_name(value: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in value).strip("_") or "data"


class OutputManager:
    """Saves raw/processed provider responses and renders compact tables."""

    def __init__(self, base_dir: str | Path = "output", *, autosave_csv: bool = True, autosave_excel: bool = False) -> None:
        self.base_dir = Path(base_dir)
        self.autosave_csv = autosave_csv
        self.autosave_excel = autosave_excel
        self.console = Console()

    def ensure_target_dirs(self, target: str) -> Path:
        root = self.base_dir / _safe_name(target)
        for sub in ["profile", "followers", "followings", "media", "captions", "hashtags", "comments", "tagged", "exports", "raw"]:
            (root / sub).mkdir(parents=True, exist_ok=True)
        return root

    def save_response(self, target: str, command: str, category: str, rows: list[dict[str, Any]]) -> dict[str, Path]:
        root = self.ensure_target_dirs(target)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        stem = f"{stamp}_{_safe_name(command)}"
        category_dir = root / _safe_name(category)
        category_dir.mkdir(parents=True, exist_ok=True)

        paths: dict[str, Path] = {}
        json_path = category_dir / f"{stem}.json"
        json_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        paths["json"] = json_path

        if self.autosave_csv:
            csv_path = category_dir / f"{stem}.csv"
            self._rows_to_df(rows).to_csv(csv_path, index=False)
            paths["csv"] = csv_path

        if self.autosave_excel:
            xlsx_path = category_dir / f"{stem}.xlsx"
            self._rows_to_df(rows).to_excel(xlsx_path, index=False)
            paths["excel"] = xlsx_path
        return paths

    def save_export(self, target: str, name: str, rows: list[dict[str, Any]], fmt: str) -> Path:
        root = self.ensure_target_dirs(target) / "exports"
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        path = root / f"{stamp}_{_safe_name(name)}.{fmt}"
        df = self._rows_to_df(rows)
        if fmt == "json":
            path.write_text(json.dumps(rows, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        elif fmt == "csv":
            df.to_csv(path, index=False)
        elif fmt in {"xlsx", "excel"}:
            path = path.with_suffix(".xlsx")
            df.to_excel(path, index=False)
        else:
            raise ValueError(f"Unsupported export format: {fmt}")
        return path

    @staticmethod
    def _rows_to_df(rows: list[dict[str, Any]]) -> pd.DataFrame:
        if not rows:
            return pd.DataFrame()
        try:
            return pd.json_normalize(rows)
        except Exception:
            return pd.DataFrame(rows)

    def render_table(self, rows: list[dict[str, Any]], *, title: str, max_rows: int = 20) -> None:
        if not rows:
            self.console.print(f"[yellow]No rows returned for {title}.[/yellow]")
            return

        table = Table(title=title, show_lines=False)
        keys = self._best_columns(rows)
        for key in keys:
            table.add_column(str(key), overflow="fold", max_width=36)
        for row in rows[:max_rows]:
            table.add_row(*[self._cell(row.get(key)) for key in keys])
        self.console.print(table)
        if len(rows) > max_rows:
            self.console.print(f"[dim]Showing {max_rows}/{len(rows)} rows. Full data saved in output folder.[/dim]")

    @staticmethod
    def _best_columns(rows: list[dict[str, Any]]) -> list[str]:
        priority = [
            "status", "username", "fullName", "name", "id", "biography", "followersCount", "followsCount",
            "url", "type", "caption", "likesCount", "commentsCount", "timestamp", "note", "error", "errorDescription",
        ]
        available = []
        for key in priority:
            if any(key in row for row in rows):
                available.append(key)
        if available:
            return available[:8]
        seen: list[str] = []
        for row in rows:
            for key in row.keys():
                if key not in seen:
                    seen.append(key)
                if len(seen) >= 8:
                    return seen
        return seen or ["value"]

    @staticmethod
    def _cell(value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False)[:240]
        return str(value)[:240]
