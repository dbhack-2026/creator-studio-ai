"""Opt-in Wikimedia photo and footage acquisition for local rendering only."""
import requests
from urllib.parse import urlsplit
from pathlib import Path
from html import unescape
import re
import logging
from collections import Counter
from itertools import islice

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
        return set(re.findall(r"[^\W_]+", value.casefold())) - stop
    wanted = tokens(query)
    return len(wanted & tokens(title)) / max(1, len(wanted))


LICENSE_CATEGORIES = ("CC-BY-4.0", "CC-Zero")
MAX_LICENSE_RESULTS = 8


def canonical_license_url(value):
    """Accept canonical and localized deed URLs only for already approved rights."""
    if not isinstance(value, str):
        return ""
    try:
        p = urlsplit(value.strip())
        if p.scheme not in ("http", "https") or p.netloc != "creativecommons.org" or p.query or p.fragment:
            return ""
        path = p.path.rstrip("/")
        path = re.sub(r"/deed\.[a-z]{2,3}(?:[-_][a-zA-Z0-9]{2,8})?$", "", path)
        canonical = "https://creativecommons.org" + path + "/"
        return canonical if canonical in LICENSES else ""
    except ValueError:
        return ""


def metadata_text(value):
    if not isinstance(value, str):
        return ""
    return unescape(re.sub("<[^>]*>", " ", value[:4000])).strip()


def discover_once(query, video=False, *, license_category=None):
    if license_category is not None and license_category not in LICENSE_CATEGORIES:
        raise ValueError("Unsupported discovery category")
    # Do not let a user-provided subject inject Commons search operators.
    expression = query[:90] if license_category is None else " ".join(re.findall(r"[^\W_]+", query[:90]))
    if not expression.strip():
        return []
    if license_category is not None:
        expression += f' incategory:"{license_category}"'
    response = requests.get("https://commons.wikimedia.org/w/api.php", params={
        "action":"query","format":"json","generator":"search","gsrsearch":expression + (" filetype:video" if video else " filetype:bitmap"),
        "gsrnamespace":6,"gsrlimit":MAX_LICENSE_RESULTS if license_category else 16,"prop":"imageinfo",
        "iiprop":"url|mime|size|extmetadata","iiextmetadatafilter":"Artist|LicenseUrl|Restrictions|ImageDescription" if license_category else "Artist|LicenseUrl|Restrictions",
        "iiurlwidth":1920}, headers=HEADERS, timeout=8 if license_category else 15, allow_redirects=False)
    if response.status_code != 200:
        log.warning('Commons search HTTP status %s', response.status_code)
        return []
    results = []
    rejected = Counter()
    for page in islice(response.json().get("query",{}).get("pages",{}).values(),
                        MAX_LICENSE_RESULTS if license_category else 16):
        for info in islice(page.get("imageinfo",[]), 1):
            meta = info.get("extmetadata",{})
            raw_license = meta.get("LicenseUrl",{}).get("value","")
            license_url = canonical_license_url(raw_license)
            artist = metadata_text(meta.get("Artist",{}).get("value",""))
            url = info.get("url","") if video else info.get("thumburl",info.get("url",""))
            source = info.get("descriptionurl","")
            if license_url not in LICENSES:
                rejected["unsupported_license"] += 1
                # Log only a bounded, sanitized license identifier, not arbitrary metadata.
                log.warning("Unsupported Commons license: %s", re.sub(r"[^a-zA-Z0-9:/._-]", "?", str(raw_license)[:120]))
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
                rejected["video_size"] += 1
                continue
            score = relevance(query, page.get("title", ""))
            description = metadata_text(meta.get("ImageDescription",{}).get("value",""))
            if license_category:
                # Search metadata is a retrieval hint, never visual certification.
                # All query words must appear across title and description, with
                # at least one specific word in title. Pixel gate is still mandatory.
                combined = relevance(query, page.get("title", "") + " " + description)
                if score <= 0 or combined < 1.0:
                    rejected["relevance"] += 1
                    continue
            elif score < 0.67:
                rejected["relevance"] += 1
                continue
            results.append({"title":page.get("title", ""), "relevance":score,"url":url,"source":source,"photographer":artist,"license":LICENSES[license_url],
                            "license_url":license_url,"kind":"video" if video else "image","provider":"commons"})
            if license_category:
                results[-1].update(description=description, discovery_category=license_category)
    log.warning('Commons search: %d accepted, rejected=%s', len(results), dict(rejected))
    return sorted(results, key=lambda item: -item['relevance'])

def discover_licensed(query, video=False):
    """Two bounded category buckets; never infer license from category membership."""
    unique = {}
    for category in LICENSE_CATEGORIES:
        try:
            items = discover_once(query, video, license_category=category)
        except (requests.RequestException, ValueError) as exc:
            log.warning("Commons category discovery failed: %s", type(exc).__name__)
            continue
        for item in items[:MAX_LICENSE_RESULTS]:
            unique.setdefault(item["source"], item)
    log.warning("Commons license-first %s: %d eligible subjects",
                "video" if video else "photo", len(unique))
    return sorted(unique.values(), key=lambda item: -item["relevance"])


def discover_licensed_video(query):
    return discover_licensed(query, video=True)


def discover(query):
    return discover_once(query)


def discover_broad(query):
    """Bounded fallback, retaining the same license and host policy."""
    # Never weaken the subject constraint to a generic two-word query.
    yield from discover_once(query)


def discover_video(query):
    return discover_once(query, video=True)


def download(url, target: Path, video=False, *, expected_bytes=None):
    if not allowed(url):
        raise ValueError("Unapproved media host")
    try:
        with requests.get(url,headers=HEADERS,stream=True,timeout=(10,25),allow_redirects=False) as r:
            mime_ok = r.headers.get("Content-Type","").split(";")[0].strip().lower() in ({"video/webm","video/ogg","video/mp4","application/ogg"} if video else {"image/jpeg","image/png"})
            if r.status_code != 200 or not mime_ok:
                # Do not emit URLs, arbitrary headers, or response bodies.
                log.warning("Commons download rejected: HTTP %d, allowed MIME=%s", r.status_code, mime_ok)
                raise ValueError("Invalid Commons media response")
            limit = (80 if video else 15)*1024*1024
            if expected_bytes is not None:
                if type(expected_bytes) is not int or not 0 < expected_bytes <= limit:
                    raise ValueError("Invalid expected media size")
                limit = expected_bytes
            announced = r.headers.get("Content-Length")
            if announced is not None and (not announced.isascii() or not announced.isdigit() or len(announced)>10 or not 0 < int(announced) <= limit):
                log.warning("Commons download rejected: invalid or oversized content length")
                raise ValueError("Invalid Commons content length")
            if expected_bytes is not None and announced is not None and int(announced) != expected_bytes:
                raise ValueError("Media size differs from verified metadata")
            total = 0
            with target.open("wb") as f:
                for chunk in r.iter_content(65536):
                    total += len(chunk)
                    if total > limit:
                        raise ValueError("Media too large")
                    f.write(chunk)
            if total == 0 or (expected_bytes is not None and total != expected_bytes) or (announced is not None and not r.headers.get("Content-Encoding") and total != int(announced)):
                log.warning("Commons download rejected: empty or incomplete response")
                raise ValueError("Incomplete Commons download")
    except Exception:
        target.unlink(missing_ok=True)
        raise

