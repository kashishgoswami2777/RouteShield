
import os
import sys
import json
import time
import logging
from pathlib import Path
from datetime import datetime, timezone

import requests
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from dotenv import load_dotenv

# Setup

# Load .env from project root (one level up from python/)
ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

ORS_API_KEY: str = os.getenv("ORS_API_KEY", "")
FRONTEND_DIR = ROOT_DIR / "frontend"

# Add python/ dir to path so we can import api_fetcher
sys.path.insert(0, str(Path(__file__).resolve().parent))
from api_fetcher   import fetch_weather, fetch_news, classify_unrest  # noqa: E402
from data_cleaner  import clean_weather, clean_news                    # noqa: E402
from file_store    import save_route_analysis                      # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

app = Flask(__name__, static_folder=str(FRONTEND_DIR))
CORS(app)

# OpenRouteService helpers

ORS_GEOCODE_URL   = "https://api.openrouteservice.org/geocode/search"
ORS_ROUTE_URL     = "https://api.openrouteservice.org/v2/directions/driving-car"
ORS_REVERSE_URL   = "https://api.openrouteservice.org/geocode/reverse"


def _decode_polyline(encoded: str) -> list[tuple[float, float]]:
    """Decode a Google-encoded polyline string into (lat, lon) tuples."""
    result: list[tuple[float, float]] = []
    index = lat = lng = 0
    while index < len(encoded):
        for is_lng in (False, True):
            result_val = shift = 0
            while True:
                b = ord(encoded[index]) - 63
                index += 1
                result_val |= (b & 0x1f) << shift
                shift += 5
                if b < 0x20:
                    break
            delta = ~(result_val >> 1) if result_val & 1 else (result_val >> 1)
            if is_lng:
                lng += delta
            else:
                lat += delta
        result.append((lat / 1e5, lng / 1e5))
    return result

def geocode_city(city_name: str) -> tuple[float, float] | None:
    if not ORS_API_KEY:
        return None
    try:
        resp = requests.get(
            ORS_GEOCODE_URL,
            params={"api_key": ORS_API_KEY, "text": city_name, "size": 1},
            timeout=10,
        )
        resp.raise_for_status()
        features = resp.json().get("features", [])
        if features:
            coords = features[0]["geometry"]["coordinates"]  # [lon, lat]
            return (coords[0], coords[1])
    except Exception as exc:
        logger.error("Geocoding failed for '%s': %s", city_name, exc)
    return None


def reverse_geocode(lon: float, lat: float) -> str | None:
    if not ORS_API_KEY:
        return None
    try:
        resp = requests.get(
            ORS_REVERSE_URL,
            params={"api_key": ORS_API_KEY, "point.lon": lon, "point.lat": lat, "size": 1},
            timeout=10,
        )
        resp.raise_for_status()
        features = resp.json().get("features", [])
        if features:
            props = features[0].get("properties", {})
            # Try locality → county → region in order of specificity
            return (
                props.get("locality")
                or props.get("county")
                or props.get("region")
                or props.get("label", "")
            )
    except Exception as exc:
        logger.error("Reverse geocoding failed for (%s, %s): %s", lon, lat, exc)
    return None


def get_route_data(src_coord: tuple, dst_coord: tuple) -> dict | None:
    """Fetch route from ORS and return polyline + decoded (lon,lat) coordinate list."""
    if not ORS_API_KEY:
        return None
    try:
        headers = {
            "Authorization": ORS_API_KEY,
            "Content-Type": "application/json",
        }
        body = {"coordinates": [list(src_coord), list(dst_coord)]}
        resp = requests.post(ORS_ROUTE_URL, json=body, headers=headers, timeout=15)
        resp.raise_for_status()
        data = resp.json()

        route    = data["routes"][0]
        encoded  = route["geometry"]          # encoded polyline string
        summary  = route.get("summary", {})

        # Decode the polyline -> list of (lat, lon)
        decoded_latlon = _decode_polyline(encoded)
        # Convert to (lon, lat) for consistency with geocode functions
        coords_lonlat  = [(lon, lat) for lat, lon in decoded_latlon]

        logger.info("Decoded %d route coordinate points", len(coords_lonlat))

        return {
            "polyline":    encoded,
            "coordinates": coords_lonlat,          # list of (lon, lat)
            "distance":    summary.get("distance"),
            "duration":    summary.get("duration"),
        }
    except Exception as exc:
        logger.error("Route fetch failed: %s", exc)
        return None


def sample_route_waypoints(
    coords_lonlat: list[tuple[float, float]],
    n_waypoints: int = 8,
) -> list[tuple[float, float]]:
    """Pick n evenly-spaced waypoints (including start and end)."""
    total = len(coords_lonlat)
    if total <= 2:
        return list(coords_lonlat)
    # We want n_waypoints total INCLUDING start & end
    indices = [round(i * (total - 1) / (n_waypoints - 1)) for i in range(n_waypoints)]
    seen: set[int] = set()
    result = []
    for idx in indices:
        if idx not in seen:
            seen.add(idx)
            result.append(coords_lonlat[idx])
    return result


def get_route_polyline(src_coord: tuple, dst_coord: tuple) -> dict | None:
    if not ORS_API_KEY:
        logger.warning("ORS_API_KEY not set - cannot fetch route polyline")
        return None
    try:
        headers = {
            "Authorization": ORS_API_KEY,
            "Content-Type": "application/json",
        }
        body = {
            "coordinates": [list(src_coord), list(dst_coord)],
        }
        logger.info("Requesting route from ORS: %s to %s", src_coord, dst_coord)
        resp = requests.post(ORS_ROUTE_URL, json=body, headers=headers, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        
        if not data.get("routes") or len(data["routes"]) == 0:
            logger.error("ORS returned no routes in response: %s", data)
            return None
        
        route = data["routes"][0]
        
        geometry = route.get("geometry")  # This is a string (encoded polyline)
        
        if not geometry:
            logger.error("No geometry in ORS response route")
            return None
        
        logger.info("Successfully fetched encoded polyline: %s...", geometry[:50])
        
        route_info = route.get("summary", {})
        distance = route_info.get("distance")  # in meters
        duration = route_info.get("duration")  # in seconds
        
        return {
            "polyline": geometry,  # Encoded polyline string (to be decoded in frontend)
            "distance": distance,
            "duration": duration
        }

    except requests.exceptions.RequestException as exc:
        logger.error("Request error fetching route polyline: %s", exc)
        if hasattr(exc, 'response') and exc.response is not None:
            logger.error("Response status: %s, text: %s", exc.response.status_code, exc.response.text)
        return None
    except Exception as exc:
        logger.error("Unexpected error fetching route polyline: %s", exc, exc_info=True)
        return None


def extract_route_cities(
    source: str,
    destination: str,
    src_coord: tuple,
    dst_coord: tuple,
    route_coords: list[tuple[float, float]],
) -> list[str]:
    """Reverse-geocode sampled route waypoints into a deduplicated city list."""
    waypoints = sample_route_waypoints(route_coords, n_waypoints=10)
    logger.info("Sampled %d waypoints from %d route coords", len(waypoints), len(route_coords))

    cities: list[str] = []
    for lon, lat in waypoints:
        city = reverse_geocode(lon, lat)
        time.sleep(0.12)          # respect ORS free-tier rate limits
        if not city:
            continue
        # Deduplicate: skip if same as the last city added (case-insensitive)
        city_short = city.split(",")[0].strip().lower()
        if cities and cities[-1].split(",")[0].strip().lower() == city_short:
            continue
        cities.append(city)
        logger.info("  waypoint → %s", city)

    # Ensure source and destination appear at the correct ends
    if not cities:
        return [source, destination]
    if cities[0].split(",")[0].strip().lower() != source.split(",")[0].strip().lower():
        cities.insert(0, source)
    if cities[-1].split(",")[0].strip().lower() != destination.split(",")[0].strip().lower():
        cities.append(destination)

    return cities

# Analysis helpers

def analyze_city(city_name: str) -> dict:
    weather_raw = fetch_weather(city_name)
    news_raw    = fetch_news(city_name, page_size=10)
    alerts      = classify_unrest(news_raw)

    # Clean data before returning / persisting
    weather_clean = clean_weather(weather_raw)
    news_clean    = clean_news(news_raw)

    return {
        "name":       city_name,
        "weather":    weather_clean,
        "news":       news_clean,
        "alerts":     alerts,
        "has_unrest": len(alerts) > 0,
    }

# Routes

@app.route("/")
def index():
    return send_from_directory(str(FRONTEND_DIR), "index.html")


@app.route("/<path:filename>")
def static_files(filename):
    return send_from_directory(str(FRONTEND_DIR), filename)


@app.route("/api/analyze", methods=["POST"])
@app.route("/api/analyze/", methods=["POST"])
def analyze_route():

    data        = request.get_json(silent=True) or {}
    source      = (data.get("source",      "") or "").strip()
    destination = (data.get("destination", "") or "").strip()

    if not source or not destination:
        return jsonify({"error": "Both 'source' and 'destination' are required."}), 400

    logger.info("Analyzing route: %s → %s", source, destination)

    # ── 1. Geocode source & destination (single call each) ──────────────────
    src_coord = geocode_city(source)
    dst_coord = geocode_city(destination)

    if not src_coord or not dst_coord:
        logger.warning("Could not geocode one or both endpoints.")
        city_names = [source, destination]
        route_data = None
    else:
        # ── 2. Fetch route ONCE — gives polyline + all coordinates ───────────
        route_data = get_route_data(src_coord, dst_coord)

        if route_data:
            city_names = extract_route_cities(
                source, destination,
                src_coord, dst_coord,
                route_data["coordinates"],
            )
        else:
            logger.warning("Route data unavailable; falling back to endpoints only.")
            city_names = [source, destination]

    logger.info("Cities to analyse (%d): %s", len(city_names), city_names)

    # ── 3. Fetch weather + news for every city ───────────────────────────────
    results: list[dict] = []
    for city in city_names:
        try:
            results.append(analyze_city(city))
        except Exception as exc:
            logger.error("Error analysing city '%s': %s", city, exc)
            results.append({"name": city, "weather": None, "news": [], "alerts": [], "has_unrest": False})

    analyzed_at = datetime.now(timezone.utc).isoformat()

    # ── 4. Persist the full analysis to files ────────────────────────────────
    try:
        save_route_analysis(
            source=source,
            destination=destination,
            cities=results,
            route_info=route_data,
            analyzed_at=analyzed_at,
        )
    except Exception as exc:
        logger.error("Failed to persist route analysis: %s", exc)

    return jsonify({
        "source":         source,
        "destination":    destination,
        "cities":         results,
        "route_polyline": route_data["polyline"]  if route_data else None,
        "route_distance": route_data["distance"]  if route_data else None,
        "route_duration": route_data["duration"]  if route_data else None,
        "analyzed_at":    analyzed_at,
    })

# Entry point

if __name__ == "__main__":
    if not ORS_API_KEY:
        logger.warning("ORS_API_KEY not set — route city extraction will be limited to source/destination only.")
    app.run(debug=True, host="0.0.0.0", port=5000)
