"""Configuration loading with safe .env expansion."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

from src.api.exceptions import ConfigurationError

_ENV_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")


def _clean_secret(value: str) -> str:
    return value.strip().strip('"').strip("'")


def _expand_env(value: Any) -> Any:
    """Recursively expand ${VAR} and ${VAR:-default} in YAML values."""
    if isinstance(value, str):
        def repl(match: re.Match[str]) -> str:
            name = match.group(1)
            default = match.group(2) or ""
            env_value = os.getenv(name)
            return _clean_secret(env_value if env_value else default)
        return _clean_secret(_ENV_PATTERN.sub(repl, value))
    if isinstance(value, list):
        return [_expand_env(item) for item in value]
    if isinstance(value, dict):
        return {key: _expand_env(item) for key, item in value.items()}
    return value


@dataclass(frozen=True)
class ConfigurationManager:
    """Loads config.yaml and exposes typed helpers."""

    config_path: Path
    data: dict[str, Any]

    @classmethod
    def load(cls, config_path: str | Path = "config.yaml") -> "ConfigurationManager":
        load_dotenv(".env", override=True)
        path = Path(config_path)
        if not path.exists():
            raise ConfigurationError("Missing config.yaml. Copy config.yaml.example to config.yaml first.")

        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:
            raise ConfigurationError(f"Invalid YAML in {path}: {exc}") from exc

        data = _expand_env(raw)
        cls._validate(data)
        return cls(config_path=path, data=data)

    @staticmethod
    def _validate(data: dict[str, Any]) -> None:
        provider = str(data.get("api_provider", "")).strip().lower()
        api_key = str(data.get("api_key", "")).strip()
        api_host = str(data.get("api_host", "")).strip()
        if not provider:
            raise ConfigurationError("config.yaml missing api_provider")
        if not api_host:
            raise ConfigurationError("config.yaml missing api_host")
        if not api_key or api_key.startswith("YOUR_") or api_key.startswith("${"):
            raise ConfigurationError("API key not loaded. Put APIFY_TOKEN=your_real_token in .env")

    def get(self, dotted_key: str, default: Any = None) -> Any:
        cur: Any = self.data
        for part in dotted_key.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return cur

    @property
    def provider(self) -> str:
        return str(self.data["api_provider"]).strip().lower()

    @property
    def api_key(self) -> str:
        return _clean_secret(str(self.data["api_key"]))

    @property
    def api_host(self) -> str:
        return str(self.data["api_host"]).rstrip("/")

    def masked_key(self) -> str:
        key = self.api_key
        if len(key) <= 12:
            return "***"
        return f"{key[:10]}...{key[-4:]}"
