"""Permanent on-disk store for every paid/slow API response.

Each response is written the moment it arrives, under out/.cache/<service>/.
Re-running anything reads from here first, so nothing is ever paid for twice
and a crash or stop at any step loses nothing.
"""
import hashlib, json, os

ROOT = os.path.join("out", ".cache")


def _path(service, key):
    h = hashlib.sha1(json.dumps(key, sort_keys=True).encode()).hexdigest()
    return os.path.join(ROOT, service, h + ".json")


def get(service, key):
    p = _path(service, key)
    if os.path.exists(p):
        with open(p) as f:
            return json.load(f)
    return None


def put(service, key, data):
    p = _path(service, key)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f)
    os.replace(tmp, p)
    return data
