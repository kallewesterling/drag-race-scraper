"""Download and cache Parsoid HTML for Wikipedia pages."""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote

import requests
import yaml
from slugify import slugify

CACHE_DIR = Path("cache")
MAX_AGE = timedelta(days=7)
DEFAULT_USER_AGENT = "drag-race-scraper/0.2 (https://github.com/kallewesterling/drag-race-scraper)"


def load_settings(path: Path = Path("settings.yml")) -> dict:
    """Optional settings: ACCESS_TOKEN, APP_NAME, EMAIL. All may be absent."""
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text()) or {}


def cache_path(page: str, cache_dir: Path = CACHE_DIR) -> Path:
    return cache_dir / f"{slugify(page)}.html"


def _session(settings: dict) -> requests.Session:
    s = requests.Session()
    app, email = settings.get("APP_NAME"), settings.get("EMAIL")
    s.headers["User-Agent"] = f"{app} ({email})" if app and email else DEFAULT_USER_AGENT
    if token := settings.get("ACCESS_TOKEN"):
        s.headers["Authorization"] = f"Bearer {token}"
    return s


def page_url(page: str) -> str:
    return "https://en.wikipedia.org/api/rest_v1/page/html/" + quote(page.replace(" ", "_"), safe="")


def fetch_pages(
    pages: list[str],
    cache_dir: Path = CACHE_DIR,
    refresh: bool = False,
    max_age: timedelta = MAX_AGE,
    delay: float = 0.5,
) -> dict[str, Path | None]:
    """Make sure each page is cached; return page -> cached path (None if it failed)."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    session = _session(load_settings())
    result: dict[str, Path | None] = {}
    for page in pages:
        path = cache_path(page, cache_dir)
        fresh = path.exists() and datetime.now() - datetime.fromtimestamp(path.stat().st_mtime) < max_age
        if fresh and not refresh:
            result[page] = path
            continue
        resp = session.get(page_url(page), timeout=30)
        if resp.status_code == 200:
            path.write_text(resp.text)
            result[page] = path
        else:
            print(f"[WARN] could not download {page!r}: HTTP {resp.status_code}")
            result[page] = path if path.exists() else None
        time.sleep(delay)
    return result
