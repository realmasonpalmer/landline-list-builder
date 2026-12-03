"""GMaps Extractor API v2 (https://cloud.gmapsextractor.com/api/v2/search)."""
import os, requests

DEFAULT_URL = "https://cloud.gmapsextractor.com/api/v2/search"


def lookup(name, city, state):
    """Search Maps for one company. Returns a list of {maps_name, phone, website, domain, address, category}."""
    q = " ".join(x for x in (name, city, state) if x)
    r = requests.post(
        os.environ.get("MAPS_API_URL") or DEFAULT_URL,
        json={"q": q, "page": 1, "hl": "en", "gl": "us", "extra": False},
        headers={"Authorization": f"Bearer {os.environ['MAPS_API_KEY']}"},
        timeout=90,
    )
    r.raise_for_status()
    return _parse(r.json())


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
        })
    return out
