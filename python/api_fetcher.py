import json
import logging
import os
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

# Configuration

load_dotenv()

WEATHER_API_KEY: str = os.getenv("WEATHER_API_KEY", "")
NEWS_API_KEY: str = os.getenv("NEWS_API_KEY", "")

# Political Unrest Detection

UNREST_KEYWORDS: list[str] = [
    "protest", "riot", "unrest", "curfew", "strike", "violence",
    "clash", "shutdown", "bandh", "agitation", "demonstration",
    "blockade", "uprising", "insurgency", "attack", "bomb", "blast",
    "militants", "terrorism", "arson", "looting", "political crisis",
]

WEATHER_BASE_URL = "http://api.weatherapi.com/v1/current.json"
NEWS_BASE_URL    = "https://newsapi.org/v2/everything"

OUTPUT_DIR        = Path(__file__).resolve().parent.parent / "data"
RAW_WEATHER_FILE  = OUTPUT_DIR / "raw_weather.json"   # latest global snapshot
RAW_NEWS_FILE     = OUTPUT_DIR / "raw_news.json"       # latest global snapshot


def _slugify(name: str) -> str:
    """Turn a city name into a safe directory slug."""
    name = name.strip().lower()
    name = re.sub(r"[^\w\s-]", "", name)
    name = re.sub(r"[\s]+", "_", name)
    return name[:64] or "unknown"

# Logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# WeatherAPI

def fetch_weather(location: str) -> dict[str, Any] | None:
    
    if not WEATHER_API_KEY:
        logger.error("WEATHER_API_KEY not set.")
        return None

    params = {"key": WEATHER_API_KEY, "q": location, "aqi": "no"}

    try:
        response = requests.get(WEATHER_BASE_URL, params=params, timeout=10)
        response.raise_for_status()
        raw = response.json()

        loc_info = raw.get("location", {})
        current  = raw.get("current", {})

        return {
            "location":      loc_info.get("name", location),
            "region":        loc_info.get("region", ""),
            "country":       loc_info.get("country", ""),
            "temperature":   current.get("temp_c"),
            "feels_like_c":  current.get("feelslike_c"),
            "condition":     current.get("condition", {}).get("text", ""),
            "humidity":      current.get("humidity"),
            "wind_kph":      current.get("wind_kph"),
            "visibility_km": current.get("vis_km"),
            "fetched_at":    datetime.now(timezone.utc).isoformat(),
        }

    except requests.exceptions.HTTPError as exc:
        logger.error("HTTP error fetching weather for '%s': %s", location, exc)
    except requests.exceptions.ConnectionError:
        logger.error("Connection error fetching weather for '%s'.", location)
    except requests.exceptions.Timeout:
        logger.error("Timeout fetching weather for '%s'.", location)
    except (KeyError, ValueError) as exc:
        logger.error("Unexpected response for '%s': %s", location, exc)

    return None

def fetch_news(location: str, page_size: int = 5) -> list[dict[str, Any]]:
    # Falling back to Google News RSS to bypass strict NewsAPI rate limits / HTTP 429
    url = f"https://news.google.com/rss/search?q={urllib.parse.quote(location)}&hl=en-US&gl=US&ceid=US:en"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
    }

    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        root = ET.fromstring(response.content)

        articles = []
        for item in root.findall('.//item')[:page_size]:
            articles.append({
                "location":     location,
                "title":        item.findtext('title') or "",
                "description":  item.findtext('description') or "", 
                "source":       item.findtext('source') or "",
                "url":          item.findtext('link') or "",
                "published_at": item.findtext('pubDate') or "",
                "fetched_at":   datetime.now(timezone.utc).isoformat(),
            })
        return articles
    
    except requests.exceptions.HTTPError as exc:
        logger.error("HTTP error fetching news for '%s': %s", location, exc)
    except requests.exceptions.ConnectionError:
        logger.error("Connection error fetching news for '%s'.", location)
    except requests.exceptions.Timeout:
        logger.error("Timeout fetching news for '%s'.", location)
    except Exception as exc:
        logger.error("Unexpected response for '%s': %s", location, exc)

    return []

# Save

def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def save_raw_data(
    weather: dict[str, Any] | None,
    news: list[dict[str, Any]],
    location: str = "unknown",
) -> None:
    """Persist raw API payloads both globally and per-city."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Derive city name from weather payload if possible
    city = (weather or {}).get("location", location)

    # ── global snapshots (overwritten each run) ──────────────────────────────
    _write_json(RAW_WEATHER_FILE, weather or {})
    _write_json(RAW_NEWS_FILE,    news)

    # ── per-city raw files ───────────────────────────────────────────────────
    slug     = _slugify(city)
    city_dir = OUTPUT_DIR / "cities" / slug
    _write_json(city_dir / "raw_weather.json", weather or {})
    _write_json(city_dir / "raw_news.json",    news)

    logger.info("Raw data saved → data/cities/%s/ (and global snapshots)", slug)

# Political Unrest Classifier

def classify_unrest(articles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    
    alerts: list[dict[str, Any]] = []
    for article in articles:
        text = " ".join([
            article.get("title", ""),
            article.get("description", ""),
        ]).lower()
        matched = [kw for kw in UNREST_KEYWORDS if kw in text]
        if matched:
            alerts.append({**article, "matched_keywords": matched})
    return alerts

# Public API (called by frontend / other modules)

def fetch_and_save(location: str) -> dict[str, Any]:
    """Fetch weather + news for a location, persist raw files, and return data."""
    logger.info("Fetching data for location: '%s'", location)

    weather = fetch_weather(location)
    news    = fetch_news(location)

    save_raw_data(weather, news, location=location)

    return {
        "metadata": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "location":     location,
        },
        "weather": weather,
        "news":    news,
    }

# CLI entry point

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python api_fetcher.py <location>")
        print('Example: python api_fetcher.py "Delhi"')
        sys.exit(1)

    user_location = sys.argv[1].strip()
    result = fetch_and_save(user_location)
    print(json.dumps(result, indent=2, ensure_ascii=False))