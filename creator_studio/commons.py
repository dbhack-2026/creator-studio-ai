"""Opt-in Wikimedia photo acquisition for local rendering only."""
import requests
from urllib.parse import urlsplit
from pathlib import Path
from html import unescape
import re
import logging
from collections import Counter

log = logging.getLogger(__name__)

HEADERS = {"User-Agent": "CreatorStudioAI/0.1 (https://github.com/dbhack-2026/creator-studio-ai)"}
LICENSES = {f"https://creativecommons.org/licenses/by/{version}/": f"CC-BY-{version}"
            for version in ("1.0", "2.0", "2.5", "3.0", "4.0")}
LICENSES["https://creativecommons.org/publicdomain/zero/1.0/"] = "CC0"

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


def discover_once(query, video=False):
    response = requests.get("https://commons.wikimedia.org/w/api.php", params={
        "action":"query","format":"json","generator":"search","gsrsearch":query[:90] + (" filetype:video" if video else " filetype:bitmap"),
        "gsrnamespace":6,"gsrlimit":16,"prop":"imageinfo",
        "iiprop":"url|mime|size|extmetadata","iiextmetadatafilter":"Artist|LicenseUrl|Restrictions",
        "iiurlwidth":1920}, headers=HEADERS, timeout=15, allow_redirects=False)
    if response.status_code != 200:
        log.warning('Commons search HTTP status %s', response.status_code)
        return []
    results = []
    rejected = Counter()
    for page in response.json().get("query",{}).get("pages",{}).values():
        for info in page.get("imageinfo",[]):
            meta = info.get("extmetadata",{})
            license_url = meta.get("LicenseUrl",{}).get("value","").replace("http://","https://",1)
            artist = unescape(re.sub("<[^>]*>","",meta.get("Artist",{}).get("value",""))).strip()
            url = info.get("url","") if video else info.get("thumburl",info.get("url",""))
            source = info.get("descriptionurl","")
            # Wikimedia sometimes omits the trailing slash in canonical license URLs.
            license_url = license_url.strip().rstrip("/") + "/"
            if license_url not in LICENSES:
                rejected["unsupported_license"] += 1
                # Log only a bounded, sanitized license identifier, not arbitrary metadata.
                log.warning("Unsupported Commons license: %s", re.sub(r"[^a-zA-Z0-9:/._-]", "?", license_url[:120]))
                continue
            if not artist:
                rejected["missing_artist"] += 1
                continue
            if meta.get("Restrictions",{}).get("value"):
                rejected["reuse_restrictions"] += 1
                continue
            if info.get("mime") not in ({"video/webm","video/ogg","video/mp4","application/ogg"} if video else {"image/jpeg","image/png"}) or not allowed(url) or not source.startswith("https://commons.wikimedia.org/"):
                rejected["mime_or_host"] += 1
                continue
            width = info.get("width", 0)
            height = info.get("height", 0)
            if not isinstance(width, int) or not isinstance(height, int) or min(width, height) < 480:
                rejected["dimensions"] += 1
                continue
            if video and (not isinstance(info.get("size"), int) or not 0 < info["size"] <= 80*1024*1024):
                continue
            score = relevance(query, page.get("title", ""))
            if score < 0.67:
                rejected["relevance"] += 1
                continue
            results.append({"title":page.get("title", ""), "relevance":score,"url":url,"source":source,"photographer":artist,"license":LICENSES[license_url],
                            "license_url":license_url,"kind":"video" if video else "image","provider":"commons"})
    log.warning('Commons search: %d accepted, rejected=%s', len(results), dict(rejected))
    return sorted(results, key=lambda item: -item['relevance'])

def discover(query):
    return discover_once(query)


def discover_broad(query):
    """Bounded fallback, retaining the same license and host policy."""
    # Never weaken the subject constraint to a generic two-word query.
    yield from discover_once(query)


def discover_video(query):
    return discover_once(query, video=True)


def download(url, target: Path, video=False):
    if not allowed(url):
        raise ValueError("Unapproved media host")
    try:
        with requests.get(url,headers=HEADERS,stream=True,timeout=(10,25),allow_redirects=False) as r:
            if r.status_code != 200 or r.headers.get("Content-Type","").split(";")[0] not in ({"video/webm","video/ogg","video/mp4","application/ogg"} if video else {"image/jpeg","image/png"}):
                raise ValueError(f"Invalid image response: HTTP {r.status_code}")
            total = 0
            with target.open("wb") as f:
                for chunk in r.iter_content(65536):
                    total += len(chunk)
                    if total > (80 if video else 15)*1024*1024:
                        raise ValueError("Media too large")
                    f.write(chunk)
    except Exception:
        target.unlink(missing_ok=True)
        raise
