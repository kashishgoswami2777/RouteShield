# RouteShield — File Storage Schema

This document replaces `database/schema.sql`. RouteShield now stores all
persistent data as **JSON files** under the `data/` directory. No database
server is required.

## Directory Layout

```
data/
├── cleaned_data.json          # Latest cleaned weather+news per city (list)
├── history.json               # Index of all past route analyses (newest first)
│
├── cities/
│   └── <city_slug>/           # One folder per city (e.g. "delhi", "mumbai")
│       ├── weather.json       # Latest cleaned weather snapshot
│       ├── news.json          # Latest cleaned news articles
│       └── alerts.json        # News articles classified as unrest signals
│
└── routes/
    └── <route_slug>/          # One folder per route analysis run
        ├── route_info.json    # Source, destination, distance, duration, counts
        ├── cities.json        # Ordered list of city names along the route
        └── analysis.json      # Full per-city analysis (weather, news, alerts)
```

## File Schemas

### `history.json`
```json
[
  {
    "slug":        "delhi__to__mumbai__20260407183000",
    "source":      "Delhi",
    "destination": "Mumbai",
    "analyzed_at": "2026-04-07T18:30:00+00:00",
    "city_count":  8,
    "unrest_count": 1
  }
]
```

### `data/cities/<slug>/weather.json`
```json
{
  "location":      "Delhi",
  "region":        "Delhi",
  "country":       "India",
  "temperature_c": 32.0,
  "feels_like_c":  36.5,
  "condition":     "Partly cloudy",
  "humidity_pct":  55,
  "wind_kph":      14.0,
  "visibility_km": 6.0,
  "fetched_at":    "2026-04-07T18:30:00+00:00",
  "cleaned_at":    "2026-04-07T18:30:01+00:00"
}
```

### `data/cities/<slug>/news.json`
```json
[
  {
    "location":     "Delhi",
    "title":        "Article title…",
    "description":  "Short description…",
    "source":       "The Hindu",
    "url":          "https://…",
    "published_at": "2026-04-07T10:00:00Z",
    "fetched_at":   "2026-04-07T18:30:00+00:00",
    "cleaned_at":   "2026-04-07T18:30:01+00:00"
  }
]
```

### `data/cities/<slug>/alerts.json`
Same structure as `news.json` but each article also has:
```json
{ "matched_keywords": ["protest", "riot"] }
```

### `data/routes/<slug>/route_info.json`
```json
{
  "source":         "Delhi",
  "destination":    "Mumbai",
  "analyzed_at":    "2026-04-07T18:30:00+00:00",
  "city_count":     8,
  "unrest_count":   1,
  "route_polyline": "encoded_polyline_string…",
  "route_distance": 1462000,
  "route_duration": 54300
}
```

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/analyze` | Analyse a route; persists results to files |
| GET  | `/api/history` | Return recent route analysis index |

## Python Modules

| Module | Purpose |
|--------|---------|
| `python/api_fetcher.py` | Fetch raw weather & news from external APIs |
| `python/data_cleaner.py` | Clean & normalise raw data; write city JSON files |
| `python/file_store.py` | Read/write all JSON files; main persistence layer |
| `python/db_insert.py` | Backward-compat shim → re-exports from `file_store.py` |
| `python/app.py` | Flask server; orchestrates fetch → clean → store → respond |
