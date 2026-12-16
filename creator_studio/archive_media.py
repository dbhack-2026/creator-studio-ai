"""Bounded, keyless Internet Archive footage with strict CC attribution."""
import logging
import re
import time
from urllib.parse import quote, unquote, urljoin, urlsplit

import requests
from .commons import HEADERS, LICENSES, relevance

log = logging.getLogger(__name__)
MAX_BYTES = 80 * 1024 * 1024
MAX_REDIRECTS = 2
IDENT = re.compile(r"[A-Za-z0-9_.-]{1,100}")
FILENAME = re.compile(r"[A-Za-z0-9_. -]{1,180}\.mp4", re.I)
CDN_HOST = re.compile(r"ia\d{3,12}(?:\.us)?\.archive\.org")
REDIRECTS = {301, 302, 303, 307, 308}


def valid_identity(ident, name):
    return (isinstance(ident, str) and IDENT.fullmatch(ident) is not None
            and ident not in (".", "..") and isinstance(name, str)
            and FILENAME.fullmatch(name) is not None)


def discover(query):
    # AND all literal subject words, independently of order; never drop the
    # subject to broaden recall. The renderer still verifies actual pixels.
    words = re.findall(r"[a-zA-Z0-9]+", query[:120])[:12]
    if not words:
        return []
    expression = "mediatype:movies AND " + " AND ".join('title:"' + word + '"' for word in words)
    deadline = time.monotonic() + 20
    r = requests.get("https://archive.org/advancedsearch.php",
                     params={"q": expression, "fl[]": ["identifier", "title"],
                             "rows": 5, "output": "json"},
                     headers=HEADERS, timeout=8, allow_redirects=False)
    if r.status_code != 200:
        log.info("Archive search HTTP %s", r.status_code)
        return []
    out = []
    for item in r.json().get("response", {}).get("docs", [])[:5]:
        if time.monotonic() >= deadline:
            break
        ident = item.get("identifier", "")
        if not valid_identity(ident, "clip.mp4"):
            continue
        try:
            m = requests.get("https://archive.org/metadata/" + ident, headers=HEADERS,
                             timeout=min(8, max(1, deadline - time.monotonic())),
                             allow_redirects=False)
            if m.status_code != 200:
                continue
            data = m.json()
        except (requests.RequestException, ValueError):
            continue
        meta = data.get("metadata", {})
        lic, author, title = (meta.get(k, "") for k in ("licenseurl", "creator", "title"))
        if not all(isinstance(v, str) and v.strip() for v in (lic, author, title)):
            continue
        lic = lic.replace("http://", "https://", 1).strip().rstrip("/") + "/"
        if (lic not in LICENSES or meta.get("access-restricted-item")
                or meta.get("rights") or relevance(query, title) < .67):
            continue
        for f in data.get("files", [])[:200]:
            name = f.get("name", "")
            if not valid_identity(ident, name) or f.get("private"):
                continue
            try:
                size = int(f.get("size", 0))
            except (TypeError, ValueError):
                continue
            if not 0 < size <= MAX_BYTES:
                continue
            out.append(dict(url="https://archive.org/download/" + ident + "/" + quote(name, safe=""),
                            source="https://archive.org/details/" + ident, photographer=author.strip(),
                            title=title, license=LICENSES[lic], license_url=lic,
                            provider="archive", kind="video"))
            break
    log.info("Archive search: %d eligible items", len(out))
    return out


def _identity(url, *, cdn=False):
    """Return exact decoded identifier/filename, not a broad URL prefix."""
    try:
        if not isinstance(url, str) or any(ord(c) < 33 for c in url):
            return None
        p = urlsplit(url)
        if p.scheme != "https" or p.query or p.fragment or p.username or p.password:
            return None
        if p.netloc == "archive.org":
            parts = p.path.split("/")
            if len(parts) != 4 or parts[1] != "download":
                return None
        elif cdn and CDN_HOST.fullmatch(p.netloc):
            # Archive storage URLs are /<numeric-shard>/items/<id>/<file>.
            parts = p.path.split("/")
            if len(parts) != 5 or not parts[1].isdigit() or parts[2] != "items":
                return None
        else:
            return None
        ident, name = (unquote(x, errors="strict") for x in parts[-2:])
        return (ident, name) if valid_identity(ident, name) else None
    except (TypeError, ValueError, UnicodeError):
        return None


def allowed(url):
    return _identity(url) is not None


def download(url, target):
    identity = _identity(url)
    if identity is None:
        raise ValueError("Unapproved Archive URL")
    try:
        for hop in range(MAX_REDIRECTS + 1):
            with requests.get(url, headers=HEADERS, stream=True,
                              timeout=(10, 30), allow_redirects=False) as r:
                if r.status_code in REDIRECTS:
                    location = r.headers.get("Location")
                    if not location or hop == MAX_REDIRECTS:
                        raise ValueError("Archive redirect limit or missing location")
                    next_url = urljoin(url, location)
                    if _identity(next_url, cdn=True) != identity:
                        raise ValueError("Archive redirect changed host or asset")
                    url = next_url
                    continue
                mime = r.headers.get("Content-Type", "").split(";")[0].strip().lower()
                if r.status_code != 200 or mime not in ("video/mp4", "application/octet-stream"):
                    raise ValueError("Archive download unavailable")
                announced = r.headers.get("Content-Length")
                if announced is not None and not 0 < int(announced) <= MAX_BYTES:
                    raise ValueError("Archive clip exceeds size limit")
                total = 0
                with target.open("wb") as f:
                    for chunk in r.iter_content(65536):
                        total += len(chunk)
                        if total > MAX_BYTES:
                            raise ValueError("Archive clip exceeds size limit")
                        f.write(chunk)
                if total == 0 or (announced is not None and total != int(announced)):
                    raise ValueError("Archive download incomplete")
                return
    except Exception:
        target.unlink(missing_ok=True)
        raise
