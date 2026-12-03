import os, requests, phonenumbers
from . import store
from urllib.parse import urlparse


def e164(raw):
    try:
        p = phonenumbers.parse(raw, "US")
        return phonenumbers.format_number(p, phonenumbers.PhoneNumberFormat.E164) if phonenumbers.is_valid_number(p) else ""
    except phonenumbers.NumberParseException:
        return ""


def domain(url):
    if not url:
        return ""
    host = urlparse(url if "//" in url else "//" + url).netloc.lower()
    return host.removeprefix("www.")


class TwilioError(Exception):
    pass


def line_type(num):
    """Twilio Lookup v2 line type ('landline', 'mobile', 'nonFixedVoip', ...). Blank if not configured."""
    sid, tok = os.environ.get("TWILIO_ACCOUNT_SID"), os.environ.get("TWILIO_AUTH_TOKEN")
    if not num:
        return ""
    cached = store.get("twilio", num)
    if cached is not None:
        return ((cached.get("line_type_intelligence") or {}).get("type")) or ""
    if not (sid and tok):
        return ""
    import time
    for attempt in range(4):
        r = requests.get(f"https://lookups.twilio.com/v2/PhoneNumbers/{num}",
                         params={"Fields": "line_type_intelligence"}, auth=(sid, tok), timeout=30)
        if r.status_code not in (429, 500, 502, 503, 504):
            break
        time.sleep(5 * (attempt + 1))
    if not r.ok:
        raise TwilioError(f"HTTP {r.status_code}: {r.text[:200]}")
    data = store.put("twilio", num, r.json())
    return ((data.get("line_type_intelligence") or {}).get("type")) or ""


def root_domain(d):
    """Loose match key: drop subdomains (law.firm.com -> firm.com; keeps co.uk-style 3 labels)."""
    parts = (d or "").lower().removeprefix("www.").split(".")
    if len(parts) > 2 and len(parts[-2]) <= 3 and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:]) if len(parts) >= 2 else ""
