import os, requests


def lookup(name, city, state):
    """Query the Maps extractor; return the best result as {phone, website, maps_name, address}."""
    q = f"{name} {city} {state}".strip()
    headers = {"Authorization": f"Bearer {os.environ.get('MAPS_API_KEY','')}"}
    r = requests.get(os.environ["MAPS_API_URL"], params={"query": q, "limit": 3}, headers=headers, timeout=60)
    r.raise_for_status()
    return _parse(r.json())


def _parse(data):
    # Adjust field names here to match your extractor's response.
    items = data if isinstance(data, list) else data.get("results") or data.get("data") or []
    out = []
    for it in items:
        out.append({
            "maps_name": it.get("title") or it.get("name") or "",
            "phone": it.get("phone") or it.get("phoneNumber") or it.get("phone_number") or "",
            "website": it.get("website") or it.get("site") or "",
            "address": it.get("address") or it.get("full_address") or "",
            "category": it.get("category") or it.get("categoryName") or "",
        })
    return out
