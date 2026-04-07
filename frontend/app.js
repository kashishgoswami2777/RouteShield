const API_BASE = window.ROUTESHIELD_API_BASE
  || (window.location.port && window.location.port !== "5000" ? "http://127.0.0.1:5000" : "");

// Elements
const form             = document.getElementById("route-form");
const srcInput         = document.getElementById("source");
const dstInput         = document.getElementById("destination");
const analyzeBtn       = document.getElementById("analyze-btn");
const btnText          = analyzeBtn.querySelector(".btn-text");
const btnLoader        = analyzeBtn.querySelector(".btn-loader");
const loadingOverlay   = document.getElementById("loading-overlay");
const loadingMsg       = document.getElementById("loading-msg");
const resultsSection   = document.getElementById("results-section");
const endpointsGrid    = document.getElementById("endpoints-grid");
const stopsGrid        = document.getElementById("stops-grid");
const intermediateLabel= document.getElementById("intermediate-label");
const routeTimeline    = document.getElementById("route-timeline");
const routeLabel       = document.getElementById("route-label");
const cityCountBadge   = document.getElementById("city-count");
const unrestCountBadge = document.getElementById("unrest-count");
const clearCountBadge  = document.getElementById("clear-count");
const analyzedAtEl     = document.getElementById("analyzed-at");
const resetBtn         = document.getElementById("reset-btn");
const errorBanner      = document.getElementById("error-banner");
const errorText        = document.getElementById("error-text");
const dismissError     = document.getElementById("dismiss-error");
const mapEl            = document.getElementById("route-map");
const routeStats       = document.getElementById("route-stats");
const routeDistance    = document.getElementById("route-distance");
const routeDuration    = document.getElementById("route-duration");

// Loading state
const LOADING_MESSAGES = [
  "Plotting your route...",
  "Fetching weather along the path...",
  "Scanning news for alerts...",
  "Analyzing intermediate cities...",
  "Almost there...",
];
let loadingMsgInterval = null;

function setLoading(isLoading) {
  analyzeBtn.disabled = isLoading;
  if (btnText)   btnText.style.display   = isLoading ? "none"   : "";
  if (btnLoader) btnLoader.style.display = isLoading ? "inline" : "none";

  if (loadingOverlay) {
    loadingOverlay.hidden = !isLoading;
  }

  if (isLoading) {
    let idx = 0;
    if (loadingMsg) loadingMsg.textContent = LOADING_MESSAGES[0];
    loadingMsgInterval = setInterval(() => {
      idx = (idx + 1) % LOADING_MESSAGES.length;
      if (loadingMsg) loadingMsg.textContent = LOADING_MESSAGES[idx];
    }, 3000);
  } else {
    clearInterval(loadingMsgInterval);
  }
}

// Error helpers
function showError(msg) {
  errorText.textContent = msg;
  errorBanner.hidden = false;
}
function hideError() { errorBanner.hidden = true; }

// Map
let routeMap   = null;
let routeLayer = null;

function resetMapContainer() {
  if (routeLayer) routeLayer.remove();
  if (routeMap)   routeMap.remove();
  routeLayer = null;
  routeMap   = null;
}

async function geocodeCityName(cityName) {
  const url = new URL("https://nominatim.openstreetmap.org/search");
  url.searchParams.set("q", cityName);
  url.searchParams.set("format", "jsonv2");
  url.searchParams.set("limit", "1");
  const res = await fetch(url.toString());
  if (!res.ok) return null;
  const data = await res.json();
  if (!data.length) return null;
  return { lat: Number(data[0].lat), lon: Number(data[0].lon) };
}

// Polyline decoder (Google-encoded)
function decodePolyline(encoded) {
  const poly = [];
  let index = 0, lat = 0, lng = 0;
  while (index < encoded.length) {
    let result = 0, shift = 0, b;
    do { b = encoded.charCodeAt(index++) - 63; result |= (b & 0x1f) << shift; shift += 5; } while (b >= 0x20);
    lat += (result & 1) ? ~(result >> 1) : (result >> 1);
    result = 0; shift = 0;
    do { b = encoded.charCodeAt(index++) - 63; result |= (b & 0x1f) << shift; shift += 5; } while (b >= 0x20);
    lng += (result & 1) ? ~(result >> 1) : (result >> 1);
    poly.push([lat / 1e5, lng / 1e5]);
  }
  return poly;
}

// Map render
async function renderRouteMap(cities, encoded, distance, duration) {
  resetMapContainer();
  if (!window.L || !cities.length) return;

  routeMap = L.map(mapEl);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: "© OpenStreetMap",
  }).addTo(routeMap);
  routeLayer = L.layerGroup().addTo(routeMap);

  const points = [];
  for (const c of cities) {
    const p = await geocodeCityName(c.name);
    if (p) points.push({ ...p, unrest: c.has_unrest, name: c.name });
  }

  if (encoded) {
    const latLngs = decodePolyline(encoded);
    L.polyline(latLngs, { color: "#68d949", weight: 5, opacity: 0.85 }).addTo(routeLayer);
    routeMap.fitBounds(latLngs);
  } else if (points.length) {
    routeMap.fitBounds(points.map(p => [p.lat, p.lon]));
  }

  points.forEach((p, i) => {
    const isEndpoint = i === 0 || i === points.length - 1;
    L.circleMarker([p.lat, p.lon], {
      radius:      isEndpoint ? 9 : 6,
      color:       "#fff",
      fillColor:   p.unrest ? "#ef4444" : "#68d949",
      fillOpacity: 0.95,
      weight:      2,
    }).addTo(routeLayer).bindPopup(`<strong>${p.name}</strong><br>${p.unrest ? "⚠️ Unrest detected" : "✅ All clear"}`);
  });

  if (distance && duration) {
    routeDistance.textContent = `🛣️ ${(distance / 1000).toFixed(1)} km`;
    routeDuration.textContent = `⏱️ ${Math.round(duration / 60)} min`;
    routeStats.hidden = false;
  }
}

// Weather icon helper
function weatherIcon(condition) {
  if (!condition) return "🌡️";
  const c = condition.toLowerCase();
  if (c.includes("thunder") || c.includes("storm")) return "⛈️";
  if (c.includes("snow") || c.includes("blizzard"))  return "❄️";
  if (c.includes("rain") || c.includes("drizzle"))   return "🌧️";
  if (c.includes("cloud") || c.includes("overcast")) return "☁️";
  if (c.includes("fog")  || c.includes("mist"))      return "🌫️";
  if (c.includes("sunny") || c.includes("clear"))    return "☀️";
  if (c.includes("partly"))                           return "⛅";
  return "🌡️";
}

// Build weather HTML
function buildWeatherPanel(weather) {
  if (!weather) {
    return `<div class="weather-panel"><p class="weather-na">Weather data unavailable</p></div>`;
  }
  const icon      = weatherIcon(weather.condition);
  const temp      = weather.temperature != null ? `${weather.temperature}°C` : "—";
  const feels     = weather.feels_like_c  != null ? `${weather.feels_like_c}°C` : "—";
  const humidity  = weather.humidity      != null ? `${weather.humidity}%`       : "—";
  const wind      = weather.wind_kph      != null ? `${weather.wind_kph} kph`    : "—";
  const vis       = weather.visibility_km != null ? `${weather.visibility_km} km`: "—";
  const condition = weather.condition || "Unknown";

  return `
    <div class="weather-panel">
      <div class="weather-main">
        <span class="weather-icon">${icon}</span>
        <span class="weather-temp">${temp}</span>
      </div>
      <div class="weather-condition">${condition} · Feels like ${feels}</div>
      <div class="weather-stats">
        <div class="stat">
          <span class="stat-icon">💧</span>
          <span class="stat-label">Humidity</span>
          <span class="stat-value">${humidity}</span>
        </div>
        <div class="stat">
          <span class="stat-icon">💨</span>
          <span class="stat-label">Wind</span>
          <span class="stat-value">${wind}</span>
        </div>
        <div class="stat">
          <span class="stat-icon">👁️</span>
          <span class="stat-label">Visibility</span>
          <span class="stat-value">${vis}</span>
        </div>
      </div>
    </div>
  `;
}

// Build news/alerts panel HTML
function buildNewsPanel(alerts, news) {
  if (alerts && alerts.length > 0) {
    const alertItems = alerts.slice(0, 3).map(a => {
      const kwTags = (a.matched_keywords || []).map(kw =>
        `<span class="kw-tag">${kw}</span>`
      ).join("");
      const title = a.title ? a.title.slice(0, 90) + (a.title.length > 90 ? "…" : "") : "No title";
      const link  = a.url ? `<a href="${a.url}" target="_blank" rel="noopener">${title}</a>` : `<span>${title}</span>`;
      return `
        <li class="alert-item">
          ${link}
          <div class="alert-keywords">${kwTags}</div>
        </li>
      `;
    }).join("");

    return `
      <div class="alerts-panel">
        <div class="alerts-heading">⚠️ Unrest Detected (${alerts.length} signal${alerts.length > 1 ? "s" : ""})</div>
        <ul class="alert-list">${alertItems}</ul>
      </div>
    `;
  }

  // No unrest — show latest headlines if any
  const headlines = (news || []).filter(n => n.title).slice(0, 2);
  if (headlines.length > 0) {
    const items = headlines.map(n => {
      const title = n.title.slice(0, 80) + (n.title.length > 80 ? "…" : "");
      const link  = n.url ? `<a href="${n.url}" target="_blank" rel="noopener">${title}</a>` : `<span>${title}</span>`;
      return `<li class="news-item">${link}</li>`;
    }).join("");
    return `
      <div class="clear-panel">✅ No unrest detected</div>
      <div class="news-panel">
        <div class="news-heading">📰 Latest News</div>
        <ul class="news-list">${items}</ul>
      </div>
    `;
  }

  return `<div class="clear-panel">✅ No unrest detected · No recent news</div>`;
}

// Build a full-size city card (source / destination)
function buildCityCard(city, role, index) {
  const roleLabels  = { source: "SOURCE", destination: "DESTINATION", stop: "STOP" };
  const roleClasses = { source: "role-source", destination: "role-dest", stop: "role-stop" };
  const cardClass   = city.has_unrest ? "city-card has-unrest" : "city-card";
  const roleLabel   = roleLabels[role]  || "STOP";
  const roleCls     = roleClasses[role] || "role-stop";

  const weather = buildWeatherPanel(city.weather);
  const news    = buildNewsPanel(city.alerts, city.news);

  const region = city.weather?.region || city.weather?.country || "";

  return `
    <article class="${cardClass} city-card--${role}" style="animation-delay:${index * 0.07}s">
      <div class="card-header">
        <div class="city-rank">
          <span class="rank-num">${index + 1}</span>
        </div>
        <div class="city-info">
          <h3 class="city-name">${city.name}</h3>
          ${region ? `<p class="city-region">${region}</p>` : ""}
        </div>
        <span class="city-status-badge ${city.has_unrest ? "warning" : "safe"}">
          ${city.has_unrest ? "⚠️ Alert" : "✅ Safe"}
        </span>
      </div>
      <span class="role-badge ${roleCls}">${roleLabel}</span>
      ${weather}
      ${news}
    </article>
  `;
}

// Build a compact stop card (intermediate cities)
function buildCompactCityCard(city, index, globalIndex) {
  const w = city.weather;
  const icon   = weatherIcon(w?.condition);
  const temp   = w?.temperature != null ? `${w.temperature}°C` : "—";
  const wind   = w?.wind_kph    != null ? `${w.wind_kph} kph`  : "—";
  const humid  = w?.humidity    != null ? `${w.humidity}%`      : "—";
  const cond   = w?.condition   || "N/A";
  const region = w?.region || w?.country || "";

  const hasUnrest  = city.has_unrest;
  const topNews    = (city.alerts?.length ? city.alerts : city.news || []).slice(0, 2);

  const newsHTML = topNews.length
    ? topNews.map(n => {
        const title = (n.title || "").slice(0, 72) + ((n.title || "").length > 72 ? "…" : "");
        const kwHTML = (n.matched_keywords || []).slice(0, 2).map(k =>
          `<span class="kw-tag">${k}</span>`
        ).join("");
        return `<li class="sc-news-item">
          ${n.url
            ? `<a href="${n.url}" target="_blank" rel="noopener">${title}</a>`
            : `<span>${title}</span>`}
          ${kwHTML ? `<div class="sc-kw-row">${kwHTML}</div>` : ""}
        </li>`;
      }).join("")
    : `<li class="sc-news-item sc-news-empty">No recent news</li>`;

  return `
    <article class="stop-card ${hasUnrest ? "stop-card--unrest" : ""}" style="animation-delay:${index * 0.05}s">
      <div class="sc-header">
        <div class="sc-rank">${globalIndex}</div>
        <div class="sc-city-info">
          <h4 class="sc-city-name">${city.name.split(",")[0]}</h4>
          ${region ? `<span class="sc-region">${region}</span>` : ""}
        </div>
        <span class="sc-status ${hasUnrest ? "sc-status--alert" : "sc-status--safe"}">
          ${hasUnrest ? "⚠️" : "✅"}
        </span>
      </div>

      <div class="sc-weather">
        <span class="sc-w-icon">${icon}</span>
        <span class="sc-w-temp">${temp}</span>
        <span class="sc-w-cond">${cond}</span>
        <div class="sc-w-pills">
          <span class="sc-pill">💧 ${humid}</span>
          <span class="sc-pill">💨 ${wind}</span>
        </div>
      </div>

      <div class="sc-news">
        <div class="sc-news-head">${hasUnrest ? "⚠️ Alerts" : "📰 News"}</div>
        <ul class="sc-news-list">${newsHTML}</ul>
      </div>
    </article>
  `;
}

// Build timeline
function buildTimeline(cities) {
  return cities.map((c, i) => {
    const dot = `<div class="timeline-dot"></div>`;
    const name = c.name.split(",")[0].slice(0, 12);
    const node = `
      <div class="timeline-node ${c.has_unrest ? "unrest" : ""}" title="${c.name}">
        ${dot}
        <span class="timeline-name">${name}</span>
      </div>
    `;
    if (i < cities.length - 1) {
      const nextUnrest = cities[i + 1]?.has_unrest || c.has_unrest;
      return node + `<div class="timeline-connector ${nextUnrest ? "unrest-segment" : ""}"></div>`;
    }
    return node;
  }).join("");
}

// Render all results
function renderResults(data) {
  const { source, destination, cities, analyzed_at, route_polyline, route_distance, route_duration } = data;

  const total     = cities.length;
  const unrestCnt = cities.filter(c => c.has_unrest).length;
  const clearCnt  = total - unrestCnt;

  routeLabel.textContent = `${source} → ${destination}`;
  cityCountBadge.textContent = `${total} cit${total !== 1 ? "ies" : "y"}`;

  if (unrestCnt > 0) {
    unrestCountBadge.textContent = `${unrestCnt} Alert${unrestCnt > 1 ? "s" : ""}`;
    unrestCountBadge.hidden = false;
  } else {
    unrestCountBadge.hidden = true;
  }

  clearCountBadge.textContent = `${clearCnt} Clear`;
  clearCountBadge.hidden = clearCnt === 0;

  // Timeline
  routeTimeline.innerHTML = buildTimeline(cities);

  // Map (async — fire and forget)
  renderRouteMap(cities, route_polyline, route_distance, route_duration);

  // Split into endpoints (source + destination) and intermediate stops
  const source_city = cities[0];
  const dest_city   = cities[total - 1];
  const stops       = cities.slice(1, total - 1);

  // Render full-size endpoint cards
  endpointsGrid.innerHTML = [
    buildCityCard(source_city, "source",      0),
    buildCityCard(dest_city,   "destination", total - 1),
  ].join("");

  // Render compact intermediate stop cards
  if (stops.length > 0) {
    stopsGrid.innerHTML = stops.map((city, i) =>
      buildCompactCityCard(city, i, i + 2)   // globalIndex starts at 2 (after source=1)
    ).join("");
    stopsGrid.hidden        = false;
    intermediateLabel.hidden = false;
  } else {
    stopsGrid.hidden        = true;
    intermediateLabel.hidden = true;
  }

  analyzedAtEl.textContent = `Analyzed at ${new Date(analyzed_at).toLocaleString()}`;
  resultsSection.hidden = false;
  resultsSection.scrollIntoView({ behavior: "smooth", block: "start" });
}

// Submit
form.addEventListener("submit", async (e) => {
  e.preventDefault();
  hideError();

  const source      = srcInput.value.trim();
  const destination = dstInput.value.trim();
  if (!source || !destination) return;

  resultsSection.hidden = true;
  setLoading(true);

  try {
    const analyzeUrl = new URL("/api/analyze", API_BASE || window.location.origin).toString();
    const res = await fetch(analyzeUrl, {
      method:  "POST",
      headers: { "Content-Type": "application/json" },
      body:    JSON.stringify({ source, destination }),
    });

    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.error || `Server error ${res.status}`);
    }

    const data = await res.json();
    if (!data.cities || !data.cities.length) {
      throw new Error("No cities found for this route");
    }

    renderResults(data);
  } catch (err) {
    console.error(err);
    showError(err.message || "Failed to analyze route");
  } finally {
    setLoading(false);
  }
});

// Reset
resetBtn.addEventListener("click", () => {
  resultsSection.hidden    = true;
  stopsGrid.hidden         = true;
  intermediateLabel.hidden = true;
  resetMapContainer();
  form.reset();
  routeStats.hidden = true;
});

// Error dismiss
dismissError.addEventListener("click", hideError);