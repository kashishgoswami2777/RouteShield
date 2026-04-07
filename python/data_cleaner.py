# python/data_cleaner.py
"""
Cleans raw weather and news data fetched by api_fetcher.py and
persists the result as structured JSON files under data/.

File layout:
  data/
    raw_weather.json          ← single-location raw output from WeatherAPI
    raw_news.json             ← single-location raw output from NewsAPI
    cleaned_data.json         ← cleaned + merged result (all locations, all runs)
    cities/
      <city_name>/
        weather.json          ← cleaned weather snapshot
        news.json             ← cleaned news articles
        alerts.json           ← articles classified as unrest
"""

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

ROOT_DIR   = Path(__file__).resolve().parent.parent
DATA_DIR   = ROOT_DIR / "data"
CITIES_DIR = DATA_DIR / "cities"

RAW_WEATHER_FILE = DATA_DIR / "raw_weather.json"
RAW_NEWS_FILE    = DATA_DIR / "raw_news.json"
CLEANED_FILE     = DATA_DIR / "cleaned_data.json"

# ── helpers ───────────────────────────────────────────────────────────────────

def _safe_float(val: Any, default: float | None = None) -> float | None:
    try:
        return float(val) if val is not None else default
    except (TypeError, ValueError):
        return default


def _safe_int(val: Any, default: int | None = None) -> int | None:
    try:
        return int(val) if val is not None else default
    except (TypeError, ValueError):
        return default


def _strip(val: Any, max_len: int = 500) -> str:
    """Return a clean, length-capped string."""
    if not isinstance(val, str):
        val = str(val) if val is not None else ""
    return val.strip()[:max_len]


def _slugify(name: str) -> str:
    """Convert a city name into a safe directory name."""
    name = name.strip().lower()
    name = re.sub(r"[^\w\s-]", "", name)
    name = re.sub(r"[\s]+", "_", name)
    return name[:64] or "unknown"


# ── weather cleaner ───────────────────────────────────────────────────────────

def clean_weather(data: dict[str, Any] | None) -> dict[str, Any] | None:
    """
    Clean a raw WeatherAPI response (or the already-extracted dict from
    api_fetcher.fetch_weather).  Returns a normalised dict or None.
    """
    if not data:
        return None

    # api_fetcher already extracts the fields we need; handle both forms.
    if "temperature" in data:
        # Pre-extracted form from fetch_weather()
        return {
            "location":      _strip(data.get("location", "Unknown")),
            "region":        _strip(data.get("region", "")),
            "country":       _strip(data.get("country", "")),
            "temperature_c": _safe_float(data.get("temperature")),
            "feels_like_c":  _safe_float(data.get("feels_like_c")),
            "condition":     _strip(data.get("condition", "")),
            "humidity_pct":  _safe_int(data.get("humidity")),
            "wind_kph":      _safe_float(data.get("wind_kph")),
            "visibility_km": _safe_float(data.get("visibility_km")),
            "fetched_at":    _strip(data.get("fetched_at", "")),
            "cleaned_at":    datetime.now(timezone.utc).isoformat(),
        }

    # Raw WeatherAPI response form
    loc     = data.get("location", {})
    current = data.get("current",  {})
    return {
        "location":      _strip(loc.get("name", "Unknown")),
        "region":        _strip(loc.get("region", "")),
        "country":       _strip(loc.get("country", "")),
        "temperature_c": _safe_float(current.get("temp_c")),
        "feels_like_c":  _safe_float(current.get("feelslike_c")),
        "condition":     _strip((current.get("condition") or {}).get("text", "")),
        "humidity_pct":  _safe_int(current.get("humidity")),
        "wind_kph":      _safe_float(current.get("wind_kph")),
        "visibility_km": _safe_float(current.get("vis_km")),
        "fetched_at":    datetime.now(timezone.utc).isoformat(),
        "cleaned_at":    datetime.now(timezone.utc).isoformat(),
    }


# ── news cleaner ──────────────────────────────────────────────────────────────

def clean_news(articles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Clean a list of raw news articles (from fetch_news or raw NewsAPI articles).
    Removes articles with empty/removed titles, trims whitespace, caps lengths.
    """
    cleaned: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    for article in articles:
        title = _strip(article.get("title", ""), 200)
        # Skip [Removed] or empty titles
        if not title or title.lower() in ("[removed]", "removed", "none"):
            continue

        url = _strip(article.get("url", ""), 500)
        if url in seen_urls:
            continue
        seen_urls.add(url)

        cleaned.append({
            "location":     _strip(article.get("location", "")),
            "title":        title,
            "description":  _strip(article.get("description", ""), 400),
            "source":       _strip(article.get("source", "")),
            "url":          url,
            "published_at": _strip(article.get("published_at", "")),
            "fetched_at":   _strip(article.get("fetched_at", "")),
            "cleaned_at":   datetime.now(timezone.utc).isoformat(),
        })

    return cleaned


# ── process pipeline ──────────────────────────────────────────────────────────

def process_data(
    weather_raw: dict[str, Any] | None = None,
    news_raw:    list[dict[str, Any]] | None = None,
    location:    str = "unknown",
) -> dict[str, Any]:
    """
    Clean raw weather + news data and write:
      - data/cleaned_data.json  (appends to existing entries)
      - data/cities/<slug>/weather.json
      - data/cities/<slug>/news.json

    If weather_raw / news_raw are None the function tries to read from
    data/raw_weather.json and data/raw_news.json.

    Returns the cleaned payload dict.
    """
    # ── load from files if not provided ──────────────────────────────────────
    if weather_raw is None:
        weather_raw = _load_json(RAW_WEATHER_FILE)

    if news_raw is None:
        news_raw = _load_json(RAW_NEWS_FILE)
        if isinstance(news_raw, dict):
            # raw NewsAPI wrapper: {"articles": [...]}
            news_raw = news_raw.get("articles", [])
        if news_raw is None:
            news_raw = []

    # ── clean ─────────────────────────────────────────────────────────────────
    clean_w = clean_weather(weather_raw)
    clean_n = clean_news(news_raw)

    if clean_w:
        location = clean_w.get("location", location)

    payload = {
        "metadata": {
            "location":   location,
            "cleaned_at": datetime.now(timezone.utc).isoformat(),
            "article_count": len(clean_n),
        },
        "weather": clean_w,
        "news":    clean_n,
    }

    # ── persist to city folder ────────────────────────────────────────────────
    slug      = _slugify(location)
    city_dir  = CITIES_DIR / slug
    city_dir.mkdir(parents=True, exist_ok=True)

    _write_json(city_dir / "weather.json", clean_w or {})
    _write_json(city_dir / "news.json",    clean_n)

    logger.info("Cleaned data written to %s", city_dir)

    # ── append to global cleaned_data.json ────────────────────────────────────
    _append_to_cleaned(payload)

    return payload


# ── cleaned_data.json helpers ─────────────────────────────────────────────────

def _append_to_cleaned(payload: dict[str, Any]) -> None:
    """Append one location's cleaned payload to cleaned_data.json."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    existing: list[dict[str, Any]] = []
    if CLEANED_FILE.exists():
        try:
            existing = json.loads(CLEANED_FILE.read_text(encoding="utf-8"))
            if not isinstance(existing, list):
                existing = []
        except (json.JSONDecodeError, OSError):
            existing = []

    # Remove old entry for this location (keep only latest per city)
    loc = payload["metadata"]["location"].lower()
    existing = [e for e in existing if e.get("metadata", {}).get("location", "").lower() != loc]
    existing.append(payload)

    _write_json(CLEANED_FILE, existing)
    logger.info("cleaned_data.json updated (%d entries)", len(existing))


# ── I/O utilities ─────────────────────────────────────────────────────────────

def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _load_json(path: Path) -> Any:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("Could not read %s: %s", path, exc)
        return None


# ── CLI ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    location_arg = sys.argv[1].strip() if len(sys.argv) > 1 else "unknown"
    result = process_data(location=location_arg)
    print(json.dumps(result, indent=2, ensure_ascii=False))