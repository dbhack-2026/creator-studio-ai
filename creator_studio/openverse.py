"""Keyless Openverse image discovery; no remote asset downloads."""
import requests
from urllib.parse import urlsplit

def https_url(value):
    if not isinstance(value, str):
        return False
    try:
        p = urlsplit(value)
        return p.scheme == "https" and bool(p.hostname) and not p.username and not p.password
    except ValueError:
        return False

def discover_images(query: str, limit: int = 10) -> list[dict]:
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 120:
        raise ValueError("Query must contain 1–120 characters")
    response = requests.get("https://api.openverse.org/v1/images/",
        params={"q": query.strip(), "license": "cc0,by", "license_type": "commercial,modification",
                "page_size": max(1, min(limit, 20))},
        timeout=15, allow_redirects=False)
    if response.status_code != 200:
        raise RuntimeError("Openverse discovery unavailable")
    results = []
    for item in response.json().get("results", []):
        license_id = (item.get("license"), item.get("license_version"))
        if license_id not in {("cc0","1.0"), ("by","4.0")}:
            continue
        if not all(https_url(item.get(k)) for k in ("url","foreign_landing_url","license_url")):
            continue
        if not item.get("creator") and license_id[0] == "by":
            continue
        results.append({"kind":"image", "title":item.get("title"), "url":item["url"],
            "source":item["foreign_landing_url"], "photographer":item.get("creator"),
            "license":"CC0" if license_id[0]=="cc0" else "CC-BY-4.0",
            "license_url":item["license_url"], "verification":"unverified",
            "width":item.get("width"), "height":item.get("height")})
    return results
