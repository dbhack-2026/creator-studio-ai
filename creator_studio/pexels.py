"""Opt-in Pexels photographs with bounded, allowlisted downloads."""
import os
from urllib.parse import urlsplit
import requests
from .limits import stock_admit
from pathlib import Path

def allowed(url):
    try:
        p = urlsplit(url)
        return p.scheme == "https" and p.netloc == "images.pexels.com" and bool(p.path)
    except (ValueError, TypeError):
        return False

def discover(query, orientation="portrait"):
    key = os.getenv("PEXELS_API_KEY")
    if not key:
        return []
    if not query.strip() or len(query)>120 or orientation not in ("portrait","landscape"):
        raise ValueError("Invalid photo search")
    from .engine import ROOT
    stock_admit(ROOT)
    r = requests.get("https://api.pexels.com/v1/search", params={"query":query,"orientation":orientation,"per_page":8}, headers={"Authorization":key}, timeout=15, allow_redirects=False)
    if r.status_code != 200:
        return []
    result = []
    for item in r.json().get("photos",[])[:8]:
        url = item.get("src",{}).get("large2x","")
        source = item.get("url","")
        author = item.get("photographer","")
        if not allowed(url) or not source.startswith("https://www.pexels.com/photo/") or not author:
            continue
        result.append(dict(url=url,source=source,photographer=author,title=item.get("alt",""),kind="image",provider="pexels",license="Pexels License",license_url="https://www.pexels.com/license/"))
    return result

def download(url,target):
    if not allowed(url):
        raise ValueError("Unapproved Pexels host")
    try:
        with requests.get(url,stream=True,timeout=(10,25),allow_redirects=False) as r:
            if r.status_code != 200 or r.headers.get("Content-Type","").split(";")[0] not in ("image/jpeg","image/png"):
                raise ValueError("Invalid photo response")
            total=0
            with target.open("wb") as f:
                for chunk in r.iter_content(65536):
                    total+=len(chunk)
                    if total>15*1024*1024:
                        raise ValueError("Photo too large")
                    f.write(chunk)
    except Exception:
        target.unlink(missing_ok=True)
        raise
