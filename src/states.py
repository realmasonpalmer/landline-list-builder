"""US state helpers and the do-not-search list.

The blocked list lives in presets.yaml under `_blocked_states`. Nothing in a blocked
state is searched on Maps, kept from Apollo, written to any output file, or contacted.
"""
import re

STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon",
    "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia",
    "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}
_BY_NAME = {v.lower(): k for k, v in STATES.items()}


def abbr(x):
    """'FL' / 'Florida' / 'florida' -> 'FL'; anything else -> ''."""
    x = (x or "").strip()
    if x.upper() in STATES and (len(x) == 2):
        return x.upper()
    return _BY_NAME.get(x.lower(), "")


def state_of_location(loc):
    """'Tampa, FL' / 'Miami, Florida' / 'Florida' -> 'FL'. 'United States' -> ''."""
    for part in reversed([p.strip() for p in (loc or "").split(",")]):
        a = abbr(part)
        if a:
            return a
    return ""


def state_of_address(addr):
    """Street address like '382 Springfield Ave, Summit, NJ 07901' -> 'NJ'. '' if unknown."""
    found = re.findall(r",\s*([A-Z]{2})(?:\s+\d{5}(?:-\d{4})?)?\s*(?=,|$)", addr or "")
    for s in reversed(found):
        if s in STATES:
            return s
    return ""


def load_blocked(yaml_data):
    return {abbr(s) for s in (yaml_data.get("_blocked_states") or []) if abbr(s)}
