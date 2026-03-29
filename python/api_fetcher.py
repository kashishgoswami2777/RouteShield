<<<<<<< HEAD
import json
import logging
import os
import sys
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

OUTPUT_DIR       = Path(__file__).resolve().parent.parent / "data"
RAW_OUTPUT_FILE  = OUTPUT_DIR / "raw_data.json"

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

# NewsAPI

def fetch_news(location: str, page_size: int = 5) -> list[dict[str, Any]]:
    
    if not NEWS_API_KEY:
        logger.error("NEWS_API_KEY not set.")
        return []

    params = {
        "q":        location,
        "language": "en",
        "sortBy":   "publishedAt",
        "pageSize": page_size,
        "apiKey":   NEWS_API_KEY,
    }

    try:
        response = requests.get(NEWS_BASE_URL, params=params, timeout=10)
        response.raise_for_status()
        raw = response.json()

        articles = raw.get("articles", [])
        return [
            {
                "location":     location,
                "title":        article.get("title") or "",
                "description":  article.get("description") or "",
                "source":       (article.get("source") or {}).get("name", ""),
                "url":          article.get("url") or "",
                "published_at": article.get("publishedAt") or "",
                "fetched_at":   datetime.now(timezone.utc).isoformat(),
            }
            for article in articles
        ]

    except requests.exceptions.HTTPError as exc:
        logger.error("HTTP error fetching news for '%s': %s", location, exc)
    except requests.exceptions.ConnectionError:
        logger.error("Connection error fetching news for '%s'.", location)
    except requests.exceptions.Timeout:
        logger.error("Timeout fetching news for '%s'.", location)
    except (KeyError, ValueError) as exc:
        logger.error("Unexpected response for '%s': %s", location, exc)

    return []

# Save

def save_raw_data(
    weather: dict[str, Any] | None,
    news: list[dict[str, Any]],
    output_path: Path = RAW_OUTPUT_FILE,
) -> None:
    
    output_path.parent.mkdir(parents=True, exist_ok=True)

    payload = {
        "metadata": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "location":     weather.get("location") if weather else "unknown",
        },
        "weather": weather,
        "news":    news,
    }

    with open(output_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)

    logger.info("Raw data saved → %s", output_path)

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
    
    logger.info("Fetching data for location: '%s'", location)

    weather = fetch_weather(location)
    news    = fetch_news(location)

    save_raw_data(weather, news)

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
=======
# python/api_fetcher.py

def fetch_weather():
    # TODO: Fetch weather data from API
    pass

def fetch_news():
    # TODO: Fetch news data from API
    pass

def save_raw_data():
    # TODO: Save fetched data into JSON files
    pass

if __name__ == "__main__":
    save_raw_data()
>>>>>>> 1f552c7232f86dda5dda4ac5054203abb62858db
