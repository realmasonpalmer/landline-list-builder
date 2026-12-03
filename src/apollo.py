import os, time, requests
from . import store

URL = "https://api.apollo.io/api/v1/mixed_companies/search"


def search(preset, max_pages=5, per_page=100):
    """Yield companies from Apollo for one preset, one keyword at a time."""
    headers = {"X-Api-Key": os.environ["APOLLO_API_KEY"], "Content-Type": "application/json"}
    excl = [k.lower() for k in preset.get("exclude_keywords", [])]
    for kw in preset["keywords"]:
        for page in range(1, max_pages + 1):
            body = {
                "organization_locations": preset["locations"],
                "organization_num_employees_ranges": preset["employee_ranges"],
                "q_organization_keyword_tags": [kw],
                "page": page,
                "per_page": per_page,
            }
            data = store.get("apollo", body)
            if data is None:
                for attempt in range(5):
                    r = requests.post(URL, json=body, headers=headers, timeout=30)
                    if r.status_code != 429:
                        break
                    time.sleep(30)
                r.raise_for_status()
                data = store.put("apollo", body, r.json())
            orgs = data.get("organizations", []) + data.get("accounts", [])
            for o in orgs:
                text = f"{o.get('name','')} {' '.join(o.get('keywords') or [])}".lower()
                if any(x in text for x in excl):
                    continue
                yield {
                    "apollo_id": o.get("id"),
                    "name": o.get("name"),
                    "domain": (o.get("primary_domain") or "").lower(),
                    "city": o.get("city") or "",
                    "state": o.get("state") or "",
                    "employees": o.get("estimated_num_employees"),
                    "industry": o.get("industry") or "",
                    "search_keyword": kw,
                    "apollo_phone": (o.get("primary_phone") or {}).get("number") or o.get("phone") or "",
                }
            pages = (data.get("pagination") or {}).get("total_pages", 1)
            if page >= pages:
                break
            time.sleep(1)
