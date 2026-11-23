"""Polite OpenF1 client: throttled, retrying, with an on-disk JSON cache.

Provider terms: historical data is queried without credentials; we stay well under the
published request limits and cache every response so each query hits the API once.
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
from pathlib import Path
from typing import Any

import httpx

log = logging.getLogger(__name__)
BASE_URL = "https://api.openf1.org/v1"


class OpenF1Error(RuntimeError):
    pass


class OpenF1Client:
    def __init__(self, cache_dir: str | Path = "data/cache/openf1", min_interval_s: float = 2.5,
                 max_retries: int = 6, timeout_s: float = 120.0) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.min_interval_s = min_interval_s
        self.max_retries = max_retries
        self._last = 0.0
        self._http = httpx.Client(timeout=timeout_s)

    def _cache_path(self, endpoint: str, params: dict[str, Any]) -> Path:
        key = endpoint + "?" + "&".join(f"{k}={params[k]}" for k in sorted(params))
        return self.cache_dir / f"{endpoint}_{hashlib.sha1(key.encode()).hexdigest()[:16]}.json"

    def get(self, endpoint: str, **params: Any) -> list[dict]:
        path = self._cache_path(endpoint, params)
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        # httpx would percent-encode operators like ">=" in keys; OpenF1 expects them literally.
        query = "&".join(f"{k}={v}" for k, v in params.items())
        url = f"{BASE_URL}/{endpoint}?{query}"
        for attempt in range(self.max_retries):
            wait = self.min_interval_s - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            try:
                r = self._http.get(url)
            except httpx.HTTPError as exc:
                log.warning("OpenF1 network error %s (attempt %d)", exc, attempt + 1)
                time.sleep(2 ** attempt)
                continue
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(min(60, 4 * 2 ** attempt))
                continue
            if r.status_code == 404:  # OpenF1 uses 404 for "no rows"
                data: list[dict] = []
            elif r.status_code == 200:
                data = r.json()
            else:
                raise OpenF1Error(f"{url} -> HTTP {r.status_code}: {r.text[:200]}")
            path.write_text(json.dumps(data), encoding="utf-8")
            return data
        raise OpenF1Error(f"OpenF1 request failed after {self.max_retries} attempts: {url}")
