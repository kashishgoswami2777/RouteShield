# python/file_store.py
"""
File-based persistence layer for RouteShield.

Replaces the old SQL-based db_insert.py.  All data is stored as JSON files
under the data/ directory using the following layout:

  data/
    cleaned_data.json               ← per-city cleaned weather+news (latest)
    cities/
      <city_slug>/
        weather.json                ← latest cleaned weather
        news.json                   ← latest cleaned news articles
        alerts.json                 ← articles flagged as unrest
    routes/
      <slug>/
        route_info.json             ← route metadata (source, dest, distance…)
        cities.json                 ← ordered list of city names on the route
        analysis.json               ← full city-level analysis results
    history.json                    ← index of all route analyses (newest first)
"""

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

ROOT_DIR    = Path(__file__).resolve().parent.parent
DATA_DIR    = ROOT_DIR / "data"
CITIES_DIR  = DATA_DIR / "cities"
ROUTES_DIR  = DATA_DIR / "routes"
HISTORY_FILE = DATA_DIR / "history.json"


# ── helpers ───────────────────────────────────────────────────────────────────

def _slugify(name: str) -> str:
    name = name.strip().lower()
    name = re.sub(r"[^\w\s-]", "", name)
    name = re.sub(r"[\s]+", "_", name)
    return name[:64] or "unknown"


def _route_slug(source: str, destination: str, timestamp: str) -> str:
    ts = re.sub(r"[^\d]", "", timestamp)[:14]
    return f"{_slugify(source)}__to__{_slugify(destination)}__{ts}"


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("Could not read %s: %s", path, exc)
        return default


# ── weather ───────────────────────────────────────────────────────────────────

def save_weather(city_name: str, weather: dict[str, Any] | None) -> None:
    """Persist cleaned weather data for a city."""
    if not weather:
        return
    slug     = _slugify(city_name)
    city_dir = CITIES_DIR / slug
    _write_json(city_dir / "weather.json", weather)
    logger.info("Weather saved → %s/weather.json", slug)


def get_weather(city_name: str) -> dict[str, Any] | None:
    """Retrieve the latest cached weather for a city (or None)."""
    slug = _slugify(city_name)
    return _read_json(CITIES_DIR / slug / "weather.json")


# ── news ──────────────────────────────────────────────────────────────────────

def save_news(city_name: str, articles: list[dict[str, Any]]) -> None:
    """Persist cleaned news articles for a city."""
    slug     = _slugify(city_name)
    city_dir = CITIES_DIR / slug
    _write_json(city_dir / "news.json", articles)
    logger.info("News saved → %s/news.json (%d articles)", slug, len(articles))


def get_news(city_name: str) -> list[dict[str, Any]]:
    """Retrieve cached news articles for a city."""
    slug = _slugify(city_name)
    return _read_json(CITIES_DIR / slug / "news.json", default=[])


# ── alerts ────────────────────────────────────────────────────────────────────

def save_alerts(city_name: str, alerts: list[dict[str, Any]]) -> None:
    """Persist unrest-classified alerts for a city."""
    slug     = _slugify(city_name)
    city_dir = CITIES_DIR / slug
    _write_json(city_dir / "alerts.json", alerts)
    logger.info(
        "Alerts saved → %s/alerts.json (%d alert(s))", slug, len(alerts)
    )


def get_alerts(city_name: str) -> list[dict[str, Any]]:
    """Retrieve cached alerts for a city."""
    slug = _slugify(city_name)
    return _read_json(CITIES_DIR / slug / "alerts.json", default=[])


# ── route / full analysis ─────────────────────────────────────────────────────

def save_route_analysis(
    source:      str,
    destination: str,
    cities:      list[dict[str, Any]],
    route_info:  dict[str, Any] | None = None,
    analyzed_at: str | None = None,
) -> str:
    """
    Persist a complete route analysis to:
      data/routes/<slug>/route_info.json
      data/routes/<slug>/cities.json
      data/routes/<slug>/analysis.json
    Also appends an entry to data/history.json.

    Returns the route slug (useful for constructing URLs).
    """
    if not analyzed_at:
        analyzed_at = datetime.now(timezone.utc).isoformat()

    slug      = _route_slug(source, destination, analyzed_at)
    route_dir = ROUTES_DIR / slug
    route_dir.mkdir(parents=True, exist_ok=True)

    # ── route_info.json ──────────────────────────────────────────────────────
    info = {
        "source":         source,
        "destination":    destination,
        "analyzed_at":    analyzed_at,
        "city_count":     len(cities),
        "unrest_count":   sum(1 for c in cities if c.get("has_unrest")),
        "route_polyline": (route_info or {}).get("polyline"),
        "route_distance": (route_info or {}).get("distance"),
        "route_duration": (route_info or {}).get("duration"),
    }
    _write_json(route_dir / "route_info.json", info)

    # ── cities.json (ordered list of city names) ──────────────────────────────
    city_names = [c["name"] for c in cities]
    _write_json(route_dir / "cities.json", city_names)

    # ── analysis.json (full city data) ────────────────────────────────────────
    _write_json(route_dir / "analysis.json", cities)

    # ── per-city persistence ──────────────────────────────────────────────────
    for city in cities:
        name = city.get("name", "unknown")
        save_weather(name, city.get("weather"))
        save_news(name,    city.get("news", []))
        save_alerts(name,  city.get("alerts", []))

    # ── history.json ──────────────────────────────────────────────────────────
    _append_history({
        "slug":        slug,
        "source":      source,
        "destination": destination,
        "analyzed_at": analyzed_at,
        "city_count":  info["city_count"],
        "unrest_count":info["unrest_count"],
    })

    logger.info("Route analysis saved → data/routes/%s/", slug)
    return slug


def get_route_analysis(slug: str) -> dict[str, Any] | None:
    """Load a persisted route analysis by its slug."""
    route_dir = ROUTES_DIR / slug
    if not route_dir.exists():
        return None

    info     = _read_json(route_dir / "route_info.json", {})
    cities   = _read_json(route_dir / "analysis.json",   [])
    return {**info, "cities": cities}


# ── history ───────────────────────────────────────────────────────────────────

def _append_history(entry: dict[str, Any]) -> None:
    history: list[dict[str, Any]] = _read_json(HISTORY_FILE, default=[])
    if not isinstance(history, list):
        history = []
    # Keep unique slugs (replace if re-running)
    history = [h for h in history if h.get("slug") != entry["slug"]]
    history.insert(0, entry)   # newest first
    _write_json(HISTORY_FILE, history)


def get_history(limit: int = 20) -> list[dict[str, Any]]:
    """Return the most recent route analyses."""
    history: list[dict[str, Any]] = _read_json(HISTORY_FILE, default=[])
    return history[:limit]


# ── backward-compat shim (replaces old db_insert stubs) ─────────────────────

def connect_db():
    """No-op — file storage needs no connection."""
    pass


def insert_weather(data: dict[str, Any]) -> None:
    city = data.get("location", "unknown")
    save_weather(city, data)


def insert_news(data: list[dict[str, Any]]) -> None:
    if data:
        city = data[0].get("location", "unknown")
        save_news(city, data)


def insert_all(
    source: str = "",
    destination: str = "",
    cities: list[dict[str, Any]] | None = None,
) -> None:
    if cities:
        save_route_analysis(source, destination, cities)


# ── CLI ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )

    cmd = sys.argv[1] if len(sys.argv) > 1 else "history"

    if cmd == "history":
        print(json.dumps(get_history(), indent=2, ensure_ascii=False))
    elif cmd == "city" and len(sys.argv) > 2:
        city = sys.argv[2]
        print(json.dumps({
            "weather": get_weather(city),
            "news":    get_news(city),
            "alerts":  get_alerts(city),
        }, indent=2, ensure_ascii=False))
    else:
        print("Usage: python file_store.py history")
        print("       python file_store.py city <city_name>")
