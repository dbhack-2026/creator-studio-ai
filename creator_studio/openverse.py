"""Opt-in, keyless Openverse photo search; conservative host and license policy."""
from urllib.parse import urlsplit
import requests
import logging
from collections import Counter
log = logging.getLogger(__name__)
from .commons import HEADERS, LICENSES, allowed as commons_allowed, download as commons_download, relevance

def allowed(url):
    try:
        p = urlsplit(url)
        return commons_allowed(url) or (p.scheme == "https" and p.netloc == "live.staticflickr.com" and bool(p.path))
    except (ValueError, TypeError):
        return False

def discover(query):
    r = requests.get("https://api.openverse.org/v1/images/", params={"q":query[:90],"license":"by,cc0","page_size":12,"category":"photograph","size":"large","source":"flickr,wikimedia","mature":"false"}, headers=HEADERS, timeout=15, allow_redirects=False)
    if r.status_code != 200:
        log.warning('Openverse HTTP %s', r.status_code)
        return []
    out = []
    rejected = Counter()
    for item in r.json().get("results", [])[:12]:
        url = item.get("url") or ""
        source = item.get("foreign_landing_url") or ""
        author = item.get("creator") or ""
        lic = (item.get("license_url") or "").rstrip("/") + "/"
        w,h = item.get("width"),item.get("height")
        if not allowed(url):
            rejected["host"] += 1
            continue
        if not source.startswith("https://") or not author or lic not in LICENSES:
            rejected["provenance"] += 1
            continue
        if item.get("license") not in ("by","cc0") or not isinstance(w,int) or not isinstance(h,int) or min(w,h)<720:
            rejected["license_or_size"] += 1
            continue
        score = relevance(query,item.get("title") or "")
        if score < 0.67:
            rejected['relevance'] += 1
            continue
        out.append(dict(title=item.get("title") or "",url=url,source=source,photographer=author,license=LICENSES[lic],license_url=lic,kind="image",provider="openverse",relevance=score))
    log.warning('Openverse accepted=%d rejected=%s', len(out), dict(rejected))
    return sorted(out,key=lambda x:-x["relevance"])

def download(url,target):
    if not allowed(url):
        raise ValueError("Unapproved image host")
    if commons_allowed(url):
        return commons_download(url,target)
    try:
        with requests.get(url,headers=HEADERS,stream=True,timeout=(10,25),allow_redirects=False) as r:
            if r.status_code != 200 or r.headers.get("Content-Type","").split(";")[0] not in ("image/jpeg","image/png"):
                raise ValueError("Invalid image response")
            total=0
            with target.open("wb") as f:
                for chunk in r.iter_content(65536):
                    total+=len(chunk)
                    if total>15*1024*1024:
                        raise ValueError("Image too large")
                    f.write(chunk)
    except Exception:
        target.unlink(missing_ok=True)
        raise
