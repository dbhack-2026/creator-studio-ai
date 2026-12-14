"""Opt-in Wikimedia photo acquisition for local rendering only."""
import requests
from urllib.parse import urlsplit
from pathlib import Path
from html import unescape
import re

HEADERS = {"User-Agent": "CreatorStudioAI/0.1 (https://github.com/dbhack-2026/creator-studio-ai)"}
LICENSES = {"https://creativecommons.org/licenses/by/4.0/": "CC-BY-4.0",
            "https://creativecommons.org/publicdomain/zero/1.0/": "CC0"}

def allowed(url):
    try:
        p = urlsplit(url)
        return p.scheme == "https" and p.netloc == "upload.wikimedia.org" and p.path.startswith("/wikipedia/commons/")
    except (TypeError, ValueError):
        return False

def relevance(query, title):
    """Prefer subject matches; ignore generic file extensions and filler words."""
    stop = {"file", "jpg", "jpeg", "png", "the", "a", "of", "in", "and", "with"}
    def tokens(value):
        return set(re.findall(r"[a-z0-9]+", value.lower())) - stop
    wanted = tokens(query)
    return len(wanted & tokens(title)) / max(1, len(wanted))


def discover(query):
    response = requests.get("https://commons.wikimedia.org/w/api.php", params={
        "action":"query","format":"json","generator":"search","gsrsearch":query[:120],
        "gsrnamespace":6,"gsrlimit":8,"prop":"imageinfo",
        "iiprop":"url|mime|size|extmetadata","iiextmetadatafilter":"Artist|LicenseUrl|Restrictions",
        "iiurlwidth":1920}, headers=HEADERS, timeout=15, allow_redirects=False)
    if response.status_code != 200:
        return []
    results = []
    for page in response.json().get("query",{}).get("pages",{}).values():
        for info in page.get("imageinfo",[]):
            meta = info.get("extmetadata",{})
            license_url = meta.get("LicenseUrl",{}).get("value","").replace("http://","https://",1)
            artist = unescape(re.sub("<[^>]*>","",meta.get("Artist",{}).get("value",""))).strip()
            url = info.get("thumburl",info.get("url",""))
            source = info.get("descriptionurl","")
            if license_url not in LICENSES or not artist or meta.get("Restrictions",{}).get("value"):
                continue
            if info.get("mime") not in {"image/jpeg","image/png"} or not allowed(url) or not source.startswith("https://commons.wikimedia.org/"):
                continue
            width = info.get("width", 0)
            height = info.get("height", 0)
            if not isinstance(width, int) or not isinstance(height, int) or min(width, height) < 480:
                continue
            score = relevance(query, page.get("title", ""))
            results.append({"relevance":score,"url":url,"source":source,"photographer":artist,"license":LICENSES[license_url],
                            "license_url":license_url,"kind":"image","provider":"commons"})
    return sorted(results, key=lambda item: -item['relevance'])

def download(url, target: Path):
    if not allowed(url):
        raise ValueError("Unapproved media host")
    try:
        with requests.get(url,headers=HEADERS,stream=True,timeout=(10,25),allow_redirects=False) as r:
            if r.status_code != 200 or r.headers.get("Content-Type","").split(";")[0] not in {"image/jpeg","image/png"}:
                raise ValueError("Invalid image response")
            total = 0
            with target.open("wb") as f:
                for chunk in r.iter_content(65536):
                    total += len(chunk)
                    if total > 15*1024*1024:
                        raise ValueError("Image too large")
                    f.write(chunk)
    except Exception:
        target.unlink(missing_ok=True)
        raise
