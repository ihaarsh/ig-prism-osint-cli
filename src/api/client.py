"""Provider API client.

Default provider: Apify Actor API. The app never logs into Instagram and never
tries to bypass protections; it only calls documented provider endpoints that
you configure with your own provider token.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any
from urllib.parse import quote

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from src.api.exceptions import APIError, RateLimitError, ValidationError
from src.utils.config import ConfigurationManager


class APIClient:
    """HTTP client with pooling, retries, rate-limit handling, and row validation."""

    def __init__(self, config: ConfigurationManager, logger: logging.Logger | None = None) -> None:
        self.config = config
        self.logger = logger or logging.getLogger("ig_analytics")
        self.session = requests.Session()
        self._configure_session()

    def _configure_session(self) -> None:
        request_cfg = self.config.get("request", {})
        max_retries = int(request_cfg.get("max_retries", 3))
        retries = Retry(
            total=max_retries,
            connect=max_retries,
            read=max_retries,
            status=max_retries,
            backoff_factor=float(request_cfg.get("backoff_factor", 1.2)),
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=("GET", "POST"),
            respect_retry_after_header=True,
        )
        adapter = HTTPAdapter(
            max_retries=retries,
            pool_connections=int(request_cfg.get("pool_connections", 10)),
            pool_maxsize=int(request_cfg.get("pool_maxsize", 20)),
        )
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)
        self.session.headers.update({
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": str(request_cfg.get("user_agent", "InstagramAnalyticsCLI/2.0")),
        })

    @property
    def timeout(self) -> int:
        return int(self.config.get("request.timeout_seconds", 180))

    def run_command(self, actor_or_endpoint: str, payload: dict[str, Any]) -> list[dict[str, Any]]:
        provider = self.config.provider
        if provider == "apify":
            return self.run_apify_actor(actor_or_endpoint, payload)
        if provider in {"generic", "rest", "generic_rest"}:
            return self.run_generic_rest(actor_or_endpoint, payload)
        raise APIError(f"Unsupported provider: {provider}")

    def run_apify_actor(self, actor_id: str, payload: dict[str, Any]) -> list[dict[str, Any]]:
        if not actor_id:
            raise APIError("No Apify actor_id configured for this command.")
        actor_path = quote(actor_id.replace("/", "~"), safe="~")
        url = f"{self.config.api_host}/acts/{actor_path}/run-sync-get-dataset-items"
        params = {
            "format": "json",
            "clean": str(bool(self.config.get("apify.clean", True))).lower(),
        }
        memory = self.config.get("apify.memory_mbytes")
        if memory:
            params["memory"] = str(memory)
        headers = {"Authorization": f"Bearer {self.config.api_key}"}

        self.logger.info("Running actor=%s payload=%s", actor_id, self._redact(payload))
        start = time.time()
        response = self._request("POST", url, params=params, headers=headers, json_body=payload)
        elapsed = round(time.time() - start, 2)
        rows = self._validate_rows(response)
        self.logger.info("Actor completed actor=%s rows=%s seconds=%s", actor_id, len(rows), elapsed)
        return rows

    def run_generic_rest(self, endpoint: str, payload: dict[str, Any]) -> list[dict[str, Any]]:
        url = endpoint if endpoint.startswith("http") else f"{self.config.api_host}/{endpoint.lstrip('/')}"
        headers = {"Authorization": f"Bearer {self.config.api_key}"}
        self.logger.info("Running REST endpoint=%s payload=%s", url, self._redact(payload))
        response = self._request("POST", url, headers=headers, json_body=payload)
        return self._validate_rows(response)

    def _request(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> Any:
        try:
            resp = self.session.request(method, url, params=params, headers=headers, json=json_body, timeout=self.timeout)
        except requests.RequestException as exc:
            raise APIError(f"Network/API request failed: {exc}") from exc

        if resp.status_code == 429:
            raise RateLimitError(
                f"Provider rate limit reached. Retry-After: {resp.headers.get('Retry-After', 'not provided')}",
                status_code=429,
                body=resp.text[:1500],
            )
        if resp.status_code >= 400:
            raise APIError(
                f"Provider returned HTTP {resp.status_code}: {resp.text[:1000]}",
                status_code=resp.status_code,
                body=resp.text[:2000],
            )
        try:
            return resp.json()
        except ValueError as exc:
            raise ValidationError(f"Provider response was not JSON: {resp.text[:500]}") from exc

    @staticmethod
    def _validate_rows(data: Any) -> list[dict[str, Any]]:
        if isinstance(data, list):
            return [row if isinstance(row, dict) else {"value": row} for row in data]
        if isinstance(data, dict):
            for key in ("items", "data", "results", "records"):
                value = data.get(key)
                if isinstance(value, list):
                    return [row if isinstance(row, dict) else {"value": row} for row in value]
            return [data]
        raise ValidationError(f"Unexpected provider JSON type: {type(data).__name__}")

    @staticmethod
    def _redact(payload: dict[str, Any]) -> str:
        try:
            return json.dumps(payload, ensure_ascii=False)[:1000]
        except TypeError:
            return str(payload)[:1000]
