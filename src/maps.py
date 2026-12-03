"""GMaps Extractor API v2 (https://cloud.gmapsextractor.com/api/v2/search)."""
import os, json, time, hashlib, requests
from . import store

CACHE_DIR = os.path.join("out", ".maps_cache")


def _cache_path(q, page):
    h = hashlib.sha1(f"{q.lower().strip()}|{page}".encode()).hexdigest()
    return os.path.join(CACHE_DIR, h + ".json")

DEFAULT_URL = "https://cloud.gmapsextractor.com/api/v2/search"


def search(q, page=1):
    """One search call: up to 20 places. Cached on disk, so re-runs don't spend requests."""
    key = {"q": q.lower().strip(), "page": page}
    cached = store.get("maps", key)
    if cached is not None:
        return _parse(cached)
    cp = _cache_path(q, page)
    if os.path.exists(cp):
        with open(cp) as f:
            return _parse(store.put("maps", key, json.load(f)))
    for attempt in range(3):
        r = requests.post(
            os.environ.get("MAPS_API_URL") or DEFAULT_URL,
            json={"q": q, "page": page, "hl": "en", "gl": "us", "extra": False},
            headers={"Authorization": f"Bearer {os.environ['MAPS_API_KEY']}"},
            timeout=120,
        )
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(10 * (attempt + 1)); continue
        r.raise_for_status()
        return _parse(store.put("maps", key, r.json()))
    r.raise_for_status()


def search_all(q, max_pages=10):
    """Yield every place for a query, paging until results run out (API max 10 pages x 20)."""
    for page in range(1, max_pages + 1):
        rows = search(q, page)
        yield from rows
        if len(rows) < 20:
            break


def _parse(data):
    out = []
    for it in data.get("data") or []:
        cats = it.get("Categories") or []
        out.append({
            "maps_name": it.get("Name", ""),
            "phone": it.get("Phone", ""),
            "website": it.get("Website", ""),
            "domain": (it.get("Domain") or "").lower().removeprefix("www."),
            "address": it.get("Fulladdress", ""),
            "category": ", ".join(cats) if isinstance(cats, list) else cats,
            "place_id": it.get("Place Id", ""),
        })
    return out
