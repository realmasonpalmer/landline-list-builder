"""Step 5: pick one contact per company by tier, using Apollo.

People search (free): first name + title at a company domain.
Email enrichment (optional, 1 Apollo credit per person): work email + full name.
Every response is stored on disk, so nothing is paid for twice.
"""
import os, re, time, requests
from . import store, phones

SEARCH_URL = "https://api.apollo.io/api/v1/mixed_people/api_search"
MATCH_URL = "https://api.apollo.io/api/v1/people/bulk_match"

# (tier, title keywords in seniority order). Edit here to change who gets picked.
TIERS = [
    (1, ["founder", "owner", "managing partner", "principal", "president", "ceo", "chief executive", "managing director"]),
    (2, ["coo", "chief operating", "director of operations", "operations director", "operations manager",
         "office manager", "firm administrator"]),
    (3, ["chief revenue", "cro", "vp of sales", "vice president of sales", "head of sales", "sales director",
         "director of sales", "business development", "revenue operations", "revops", "sales operations",
         "revenue enablement", "sales enablement"]),
    (4, ["chief compliance", "cco", "compliance officer"]),
]
SEARCH_TITLES = ["founder", "owner", "managing partner", "principal", "president", "ceo", "managing director",
                 "chief operating officer", "director of operations", "operations manager", "office manager",
                 "firm administrator", "chief revenue officer", "vp of sales", "head of sales", "sales director",
                 "director of business development", "revenue operations", "sales operations",
                 "revenue enablement", "sales enablement", "chief compliance officer"]


def _headers():
    return {"X-Api-Key": os.environ["APOLLO_API_KEY"], "Content-Type": "application/json"}


def rank(title):
    """(tier, seniority index) for a title, or None if it isn't on the list."""
    t = (title or "").lower()
    t = re.sub(r"\b(vice president|vp|svp|evp|avp)\b(?!\s*(of\s*)?sales)", "vp", t)  # VP != President
    for tier, words in TIERS:
        for i, w in enumerate(words):
            if w == "president" and re.search(r"\bvp\b", t):
                continue
            if re.search(r"\b" + re.escape(w) + r"\b", t):
                return (tier, i)
    return None


def _post(url, body, service):
    data = store.get(service, body)
    if data is not None:
        return data
    for attempt in range(5):
        r = requests.post(url, json=body, headers=_headers(), timeout=60)
        if r.status_code != 429:
            break
        time.sleep(20 * (attempt + 1))
    r.raise_for_status()
    return store.put(service, body, r.json())


def best_contact(domain, require_email=True):
    """Highest-tier person at this domain who Apollo says has an email, or None. Free (people search)."""
    data = _post(SEARCH_URL, {"q_organization_domains_list": [domain], "person_titles": SEARCH_TITLES,
                              "page": 1, "per_page": 25}, "apollo_people")
    best = None
    for p in data.get("people") or []:
        r = rank(p.get("title"))
        if require_email and not p.get("has_email"):
            continue
        if r and (best is None or r < best[0]):
            best = (r, p)
    if not best:
        return None
    (tier, _), p = best
    return {"apollo_person_id": p.get("id"), "contact_first_name": p.get("first_name", ""),
            "contact_title": p.get("title", ""), "contact_tier": tier}


def enrich_emails(people, company_domains, log):
    """Work emails for {person_id: ...}, 10 per call, no phones. Costs 1 Apollo credit per match."""
    ids = list(people)
    for i in range(0, len(ids), 10):
        chunk = ids[i:i + 10]
        body = {"details": [{"id": pid} for pid in chunk],
                "reveal_personal_emails": False, "reveal_phone_number": False}
        try:
            data = _post(MATCH_URL, body, "apollo_enrich")
        except Exception as e:
            log(f"  ! email enrichment failed: {e}"); return
        for m in data.get("matches") or []:
            if not m or m.get("id") not in people:
                continue
            c = people[m["id"]]
            email = m.get("email") or ""
            c["contact_first_name"] = m.get("first_name") or c["contact_first_name"]
            c["contact_last_name"] = m.get("last_name", "")
            c["contact_email"] = email
            c["email_status"] = m.get("email_status", "")
            dom = email.split("@")[-1].lower() if "@" in email else ""
            want = company_domains[m["id"]]
            c["email_check"] = ("" if not email else "ok" if phones.root_domain(dom) == want
                                else "CHECK: email domain differs from firm")
        log(f"  emails: {min(i + 10, len(ids))}/{len(ids)}")
