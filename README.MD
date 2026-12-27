# Ebay Kleinanzeigen API

<div align="center">
  <h3 align="center">Ebay Kleinanzeigen API</h3>

  <p align="center">
    A powerful API interface for Ebay-Kleinanzeigen.de that enables you to fetch listings and specific data.
  </p>

  <p align="center">
    <b>🚀 Looking for a ready-to-use solution?</b>
    <br />
    Try it at <a href="https://kleinanzeigen-agent.de/features/developer-api"><strong>kleinanzeigen-agent.de »</strong></a>
    <br />
    ✓ Automated Search Agents
    <br />
    ✓ Search & Detail API
    <br />
    <a href="https://github.com/DanielWTE/ebay-kleinanzeigen-api/issues">Report Bug</a>
    ·
    <a href="https://github.com/DanielWTE/ebay-kleinanzeigen-api/issues">Request Feature</a>
  </p>
</div>

<p align="right">(<a href="#readme-top">back to top</a>)</p>

## Getting Started

### Want to skip the setup?

Visit [kleinanzeigen-agent.de](https://kleinanzeigen-agent.de/features/developer-api) for our hosted solution with additional features and zero configuration required.

### Prerequisites

- Python 3.12 or higher
- pip (Python package manager)
- Playwright

### Installation

1. Clone the repository

```sh
git clone https://github.com/DanielWTE/ebay-kleinanzeigen-api.git
cd ebay-kleinanzeigen-api
```

2. Install dependencies

```sh
pip install -r requirements.txt
playwright install chromium
```

`requirements.txt` is compiled from `pyproject.toml`. The pinned releases are past the disclosed advisory floors, including aiohttp >= 3.14.4, starlette >= 1.3.1, certifi >= 2026.10.19, python-multipart >= 0.0.31, opentelemetry-api >= 1.45.2 (GHSA-mf5v-w3w3-f6cg), and soupsieve >= 4.0.0 (GHSA-mmhr-3c5m-f64f).

3. Start the API

```sh
uvicorn main:app --reload
```

The API will be available at `http://localhost:8000`

Search-card `data-href` values are turned into listing URLs only when they
are a `/s-anzeige/` path on `www.kleinanzeigen.de`. Gallery `data-imgsrc`
values are returned only for `https://img.kleinanzeigen.de`. Anything else
is dropped before it is stored or fetched.

### Browser recycle

The shared Playwright Chromium is **fully restarted every 10 000 scrape
operations** (each `execute_with_semaphore` completion counts as one), even
when the worker is busy. In-flight scrapes normally finish on the old browser;
new requests wait until the restart completes. They are not cancelled. If a
scrape is still running after `BROWSER_RECYCLE_DRAIN_TIMEOUT` seconds
(default 180), recycle closes Chromium anyway. A hung navigation used to
block that wait forever, which then blocked every new scrape. This restart
avoids hung `Page.goto` timeouts and empty search pages that build up when
the same browser process runs for weeks under continuous load.

Override the interval with env:

```sh
BROWSER_RECYCLE_EVERY=10000
```

### Search concurrency

Each scraper process runs this many browser searches at once
(`BROWSER_MAX_CONCURRENT`, default **6**, previously 3). The context pool
grows with that limit and is at least 20. The same process on the remote
worker uses this default too.

The task scheduler copies this configured limit. It does not read how many
browser slots are free. A busy browser reports 0 free slots, and a scheduler
built from 0 waits forever, so the HTTP request never answers and the proxy
records a 300s timeout.

```sh
BROWSER_MAX_CONCURRENT=6
```

`GET /` reports `browser.max_concurrent`, `browser.total_requests`,
`requests_since_recycle`, `browser_generations`, and `recycle_count` for ops
checks. Every response
also carries `X-Recycle-Every`, `X-Requests-Since-Recycle`, and
`X-Recycle-Count` so the proxy admin UI can show live recycle state.
Search JSON (`GET /inserate`) does **not** include `browser_metrics`; those
pool and recycle counters stay off the public scrape body. IP-block responses
use the fixed detail `upstream blocked`, seller failures use
`Failed to fetch seller`, listing-detail failures use
`Failed to fetch listing details`, and search-card extraction failures use
`Failed to fetch listings`, so scrape URLs and exception text stay in
server logs.

Change the interval at runtime (does not rewrite env; restart reloads
`BROWSER_RECYCLE_EVERY`):

```sh
curl -X POST http://localhost:8000/browser/recycle-every \
  -H 'Content-Type: application/json' \
  -d '{"recycle_every": 500}'
```

If `requests_since_recycle` is already at or above the new value, the next
completed scrape starts a recycle.

### IP block vs empty search

A Kleinanzeigen **HTTP 403** or the “IP-Bereich gesperrt” page is a **hard
failure**: `/inserate` returns **403**, not 200 with an empty list. The page
batch re-raises that 403 instead of dropping the page and answering
`success: false`. The proxy load balancer records that as a failed attempt.
A normal HTTP 200 results page is not a block when an ad says “gesperrt” or
“abgesperrt”. Those pages also contain the letters “ip” in scripts and URLs;
only the ban-page phrases (`ip-bereich`, `vorübergehend gesperrt`,
`ip-eingeschraenkt`) count, plus a real HTTP 403.

A search that loaded `#srchrslt-adtable` but has **no cards**, or the modern
zero-result page `#saved-search-empty-result`, still returns **HTTP 200**
with `success: true` and `results: []`. The ready check does not use
`#srchrslt-results`: that node is in the shell HTML before cards hydrate.
Extraction stays scoped to `#srchrslt-adtable`.

A page that never becomes ready, or any other fetch that fails every page,
is not an empty result. `/inserate` still returns **HTTP 200** with
`success: false` and an `error` such as `page 1 hydration timeout`. That
string does not include the scrape URL. A body with `success: false` and no
`error` used to be reported as `upstream search failed`.

Keyword searches with no category must use the all-categories suffix `/k0`,
the same path shape as a category search:

`/s-/preis:MIN:MAX/seite:{page}/k0?keywords=…&locationStr=…&radius=…`

The older `/preis:…/s-seite:{page}?keywords=…` path no longer renders
`#srchrslt-adtable` (the ads are only in a JSON blob). After the empty-page
ready check, that document is reported as a successful search with zero
cards. `tests/test_url_builder.py` locks the `/k0` form. The `{page}` slot is filled by replacement. Category ids and attribute filters are not passed through `str.format`, so braces in those values stay literal.

### Browser fingerprint

Every Playwright context uses a Chromium identity that matches the **launched**
browser (`browser.version`), not a hardcoded Chrome build:

- Chrome UA only (Windows NT 10.0, macOS 10_15_7, or Linux) — never Firefox
  or Safari strings over a Chromium engine
- `Sec-CH-UA-Platform` matches the OS claimed in that UA
- `locale=de-DE`, `timezone_id=Europe/Berlin`
- `Accept-Language: de-DE,de;q=0.9,en-US;q=0.8,en;q=0.7`
- viewport `1440×900`

This keeps UA / Client Hints / locale consistent. Akamai still also scores
IP, TLS, and `navigator.webdriver`; this is only the identity slice.

### Installation using UV

#### Prerequisites

- uv package manager

#### Installation of dependencies

```sh
uv sync
```

#### Start the API

```sh
uv run uvicorn main:app --reload
```

### Installation using Docker

1. Build the Docker image. The build context skips `.venv` and git metadata (see `.dockerignore`).

```sh
docker build -t ebay-kleinanzeigen-api .
```

2. Run the Docker container

```sh
docker run -p 8000:8000 ebay-kleinanzeigen-api
```

The API will be available at `http://localhost:8000`

### API Endpoints

#### 1. Fetch Listings (Standard)

**Endpoint:** `GET /inserate`

**Description:** Retrieves a list of listings based on search criteria.

##### Query Parameters

- **`query`** *(string, optional)*: The search term (e.g., "fahrrad" to search for bicycles).
- **`location`** *(string, optional)*: The location or postal code to narrow the search (e.g., `10178` for Berlin).
- **`radius`** *(integer, optional)*: The search radius in kilometers from the specified location (e.g., `5` for a 5 km radius).
- **`min_price`** *(integer, optional)*: The minimum price in Euros for the listings (e.g., `200` for at least 200 Euros).
- **`max_price`** *(integer, optional)*: The maximum price in Euros for the listings (e.g., `500` for at most 500 Euros).
- **`page_count`** *(integer, optional)*: The number of pages to search or return (e.g., `5` for the first 5 pages, default is 1, max: 20 pages).

##### Example Request

```http
GET /inserate?query=fahrrad&location=10178&radius=5&min_price=200&page_count=5
```

#### 2. Fetch Listing Details

**Endpoint:** `GET /inserat/{id}`

**Description:** Retrieves detailed information about a specific listing.

##### Path Parameters

- **`id`** *(string)*: The unique identifier of the listing to fetch details for. The id has to be one path segment. A slash, question mark, or parent segment is rejected. Search categories and attribute filters use the same rule, so they cannot change the request path.

##### Example Request

```http
GET /inserat/12345
```

#### 2b. Fetch Seller Profile

**Endpoint:** `GET /seller/{user_id}`

**Description:** Scrapes the public seller profile (`/s-bestandsliste.html?userId=…`). For commercial sellers with a `/pro/` shop, listing counts and shop URL are merged from that page when they are missing on the profile.

Listing detail (`GET /inserat/{id}`) already includes sidebar seller fields (`id` / `user_id`, name, type, since, badges, profile URL). This endpoint adds profile-only fields: typical response time, follower count, and (on shops) ads online/total. There is no public answer-rate percentage.

```sh
curl -s http://localhost:8000/seller/1 | python -m json.tool
```

```json
{
  "success": true,
  "time_taken": 2.1,
  "data": {
    "id": "1",
    "name": "André",
    "type": "private",
    "since": "01.09.2009",
    "badges": ["TOP Zufriedenheit", "Besonders freundlich", "Besonders zuverlässig"],
    "url": "https://www.kleinanzeigen.de/s-bestandsliste.html?userId=1",
    "shop_url": null,
    "response_time": "Antwortet in der Regel innerhalb von 3 Stunden",
    "response_time_hours": 3,
    "followers": 27,
    "ads_online": null,
    "ads_total": null
  }
}
```

#### 3. Fetch Listings with Details (Combined)

**Endpoint:** `GET /inserate-detailed`

**Description:** Retrieves listings and their detailed information in a single request.

##### Query Parameters

Same as `/inserate` endpoint, plus:

- **`max_concurrent_details`** *(integer, optional)*: Maximum concurrent detail fetches (default: 5, max: 10).

##### Example Request

```http
GET /inserate-detailed?query=laptop&page_count=2&max_concurrent_details=5
```

### Documentation

#### API Response Format

All API endpoints return responses in the following JSON format:

##### API Response Format

```json
{
  "success": true,
  "time_taken": 1.23,
  "unique_results": 100,
  "data": [...],
  "performance_metrics": {
    "pages_requested": 5,
    "pages_successful": 5,
    "success_rate": 100.0,
    "average_page_time": 2.45
  }
}
```

##### Combined Endpoint Response Format

```json
{
  "success": true,
  "time_taken": 3.45,
  "unique_results": 25,
  "data": [
    {
      "adid": "123456",
      "title": "Example Item",
      "price": "100",
      "details": {
        "id": "123456",
        "description": "Full description...",
        "seller": {...},
        "location": {...}
      }
    }
  ],
  "performance_metrics": {
    "listings_found": 25,
    "details_fetched": 25,
    "success_rate": 100.0
  }
}
```

## Performance Features

## 📊 Performance Benchmarks

Performance tests conducted on **Arch Linux** with **Intel i7-1260P** processor:

| Endpoint | Operation | Avg Time | Min Time | Max Time | Success Rate | Results |
|----------|-----------|----------|----------|----------|--------------|---------|
| Root | API status check | 0.004s | 0.001s | 0.009s | 100% | - |
| Listings | 1 page search | 1.209s | 1.081s | 1.596s | 100% | 25 |
| Listings | 5 pages search | 2.436s | 2.328s | 2.532s | 100% | 125 |
| Listings | 10 pages search | 4.989s | 4.790s | 5.229s | 100% | 250 |
| Details | Single listing details | 1.072s | 0.928s | 1.276s | 100% | 1 |
| Combined | 1 page + details | 9.058s | 8.804s | 9.319s | 100% | 25 |
| Combined | 2 pages + details | 17.512s | 17.063s | 18.038s | 100% | 50 |

### Performance Highlights

- **Single page search**: ~1.2s average response time
- **10-page search**: ~5.0s average response time  
- **Individual listing details**: ~1.1s average response time
- **Combined search + details**: ~9.1s average for 1 page with full details

*All tests performed with uvloop optimization and browser context pooling enabled.*

### 🚀 Technical Features

- **uvloop Integration**: High-performance asyncio event loop
- **Context Pooling**: Efficient browser resource reuse
- **Dual-layout search scraping**: Supports legacy ``li.ad-listitem`` cards and Kleinanzeigen's modern ``li[data-clickable="card"]`` Tailwind layout (the latter is served on repeat visits in the same browser context)
- **Memory Optimization**: Automatic garbage collection and efficient processing
- **Intelligent Concurrency**: Search scrapes share the global Playwright semaphore (`BROWSER_MAX_CONCURRENT`, default 6) to limit parallel Chromium tabs

### 🔧 Production Ready

- **Clean API Responses**: Minimal overhead with essential data only
- **Resource Management**: Automatic cleanup and efficient resource usage
- **Scalable Architecture**: Handles concurrent requests efficiently
- **Docker Optimized**: Fast container builds with uv package manager

API documentation is available at `http://localhost:8000/docs` when running locally.

## License

Distributed under the MIT License. See `LICENSE` for more information.

<p align="right">(<a href="#readme-top">back to top</a>)</p>
