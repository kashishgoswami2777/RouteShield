import requests
import xml.etree.ElementTree as ET
import urllib.parse
from datetime import datetime, timezone

def fetch_rss_news(location, page_size=5):
    url = f"https://news.google.com/rss/search?q={urllib.parse.quote(location)}&hl=en-US&gl=US&ceid=US:en"
    try:
        # Add User-Agent as some Google endpoints block default python-requests
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
        }
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        root = ET.fromstring(response.content)
        articles = []
        for item in root.findall('.//item')[:page_size]:
            articles.append({
                "location": location,
                "title": item.findtext('title') or "",
                "description": item.findtext('description') or "", 
                "source": item.findtext('source') or "",
                "url": item.findtext('link') or "",
                "published_at": item.findtext('pubDate') or "",
                "fetched_at": datetime.now(timezone.utc).isoformat(),
            })
        return articles
    except Exception as e:
        print(f"Error: {e}")
        return []

print(fetch_rss_news("Delhi"))
