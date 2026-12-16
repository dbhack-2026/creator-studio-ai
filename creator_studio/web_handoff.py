"""Local-only handoff from a web-search operator to the renderer.

Search listings and extracted HTML references never authorize acquisition.
Approved entries describe already acquired files, not URLs to fetch. The
renderer checks the copied bytes and independently verifies the actual pixels.
"""
import hashlib
import json
import os
import stat
import re
from pathlib import Path
from urllib.parse import urlsplit

from .web_media import extract_references, safe_reference

MAX_MANIFEST = 128 * 1024
MAX_ITEMS = 30
MAX_APPROVED = 8
MAX_BYTES = 80 * 1024 * 1024
MAX_TOTAL = 240 * 1024 * 1024
RIGHTS = {
    "Mixkit Stock Video Free License": ("mixkit.co", "https://mixkit.co/license/modal/videoFree/"),
    "Pexels License": ("www.pexels.com", "https://www.pexels.com/license/"),
    "CC0": ("commons.wikimedia.org", "https://creativecommons.org/publicdomain/zero/1.0/"),
    "CC-BY-4.0": ("commons.wikimedia.org", "https://creativecommons.org/licenses/by/4.0/"),
}


def shot_key(query, narration):
    """Bind to the precise topic and narration, not just a shared keyword."""
    return hashlib.sha256((" ".join(query.split()).casefold()+"\n"+" ".join(narration.split())).encode()).hexdigest()


def search_reference(query, narration, page, title, html=""):
    """Create pending entries from search results; optional extracted links are reference-only."""
    if not isinstance(page, str) or safe_reference(page, page) != page:
        raise ValueError("Expected a public HTTPS page")
    return {"shot_key": shot_key(query,narration), "source": page, "title": title[:300],
            "status": "reference_only", "references": extract_references(page,html) if html else []}


def source_allowed(source, license_name, license_url):
    rule = RIGHTS.get(license_name) if isinstance(license_name,str) else None
    if not rule or rule[1] != license_url or not isinstance(source,str) or len(source)>500:
        return False
    try:
        u = urlsplit(source)
        if u.scheme != "https" or u.netloc != rule[0] or u.query or u.fragment:
            return False
        if rule[0]=="mixkit.co":
            return bool(re.fullmatch(r"/free-stock-video/[a-z0-9-]+-\d+/",u.path))
        if rule[0]=="www.pexels.com":
            return bool(re.fullmatch(r"/video/[a-z0-9-]+-\d+/",u.path))
        return u.path.startswith("/wiki/File:") and len(u.path)>11 and not any(c in u.path for c in ("..","%2f","%2F","\\"))
    except ValueError:
        return False


def read_manifest(manifest):
    """Bound the local JSON manifest; references remain untrusted."""
    manifest = Path(manifest).resolve()
    if not manifest.is_file() or manifest.stat().st_size>MAX_MANIFEST:
        raise ValueError("Missing or oversized web handoff manifest")
    with manifest.open("rb") as stream:
        payload = stream.read(MAX_MANIFEST+1)
    if len(payload)>MAX_MANIFEST:
        raise ValueError("Oversized web handoff manifest")
    raw = json.loads(payload)
    if not isinstance(raw,dict) or raw.get("version")!=1 or not isinstance(raw.get("items"),list) or len(raw["items"])>MAX_ITEMS:
        raise ValueError("Invalid web handoff manifest")
    return raw["items"]


def load_handoff(manifest):
    """Return approved candidates only; no remote access or trust in extracted URLs."""
    root=Path(manifest).resolve().parent
    items=read_manifest(manifest)
    approved=[]
    reserved=0
    seen=set()
    for item in items:
        if not isinstance(item,dict) or item.get("status")!="operator_reviewed":
            continue
        # Explicit evidence is an operator attestation, not automatic rights certification.
        source,license_name,license_url=(item.get(k) for k in ("source","license","license_url"))
        if not source_allowed(source,license_name,license_url) or item.get("acquisition")!="official_download" or item.get("restrictions_cleared") is not True:
            continue
        key,expected,name,author=(item.get(k) for k in ("shot_key","sha256","file","creator"))
        if not all(isinstance(v,str) for v in (key,expected,name,author)) or not author.strip() or len(author)>200:
            continue
        if not re.fullmatch(r"[0-9a-f]{64}",key) or not re.fullmatch(r"[0-9a-f]{64}",expected):
            continue
        # A flat directory only; no file URI, symlink, arbitrary root or traversal.
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,120}\.(?:mp4|webm|mov)",name,re.I) or name.startswith("."):
            continue
        path=root/name
        if path.is_symlink() or not path.is_file():
            continue
        size=path.stat().st_size
        if not 0<size<=MAX_BYTES or reserved+size>MAX_TOTAL or len(approved)>=MAX_APPROVED:
            continue
        if expected in seen:
            continue
        seen.add(expected)
        reserved+=size
        title=item.get("title")
        approved.append({"provider":"web_handoff","kind":"video","url":str(path),"source":source,
                         "license":license_name,"license_url":license_url,"photographer":author.strip(),
                         "title":title[:300] if isinstance(title,str) else "", "shot_key":key,"asset_sha256":expected,
                         "asset_bytes":size,"acquisition":"official_download","rights_review":"operator_attested"})
    return approved


def candidates(entries, query, narration):
    key=shot_key(query,narration)
    return [item.copy() for item in entries if item["shot_key"]==key]


def copy_verified(candidate, target):
    """Bound copying and check the exact digest before any decoding or rendering."""
    path=Path(candidate["url"])
    digest=hashlib.sha256()
    count=0
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd,"rb") as source, Path(target).open("wb") as dest:
            info = os.fstat(source.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size != candidate["asset_bytes"]:
                raise ValueError("Web handoff file changed")
            for block in iter(lambda:source.read(1024*1024),b""):
                count+=len(block)
                if count>MAX_BYTES or count>candidate["asset_bytes"]:
                    raise ValueError("Web handoff exceeds admitted bytes")
                digest.update(block)
                dest.write(block)
        if count!=candidate["asset_bytes"] or digest.hexdigest()!=candidate["asset_sha256"]:
            raise ValueError("Web handoff file changed")
    except Exception:
        Path(target).unlink(missing_ok=True)
        raise


def discovery_plan(scenes):
    """Export exact shot bindings and bounded query variants for a search operator."""
    from .visual_plan import discovery_queries
    return [{"shot_key":shot_key(scene["query"],scene["narration"]),
             "subject":scene["query"],"narration":scene["narration"],
             "queries":discovery_queries(scene["query"],scene["narration"]),
             "status":"reference_only"} for scene in scenes if scene["query"]]


def main():
    import argparse
    from .engine import validate
    parser=argparse.ArgumentParser(description="Produce shot-specific search requests; no remote access")
    parser.add_argument("spec",type=Path,help="Existing render JSON specification")
    args=parser.parse_args()
    with args.spec.open("rb") as stream:
        payload=stream.read(MAX_MANIFEST+1)
    if len(payload)>MAX_MANIFEST:
        parser.error("Specification too large")
    print(json.dumps({"version":1,"items":discovery_plan(validate(json.loads(payload))["scenes"])},indent=2))


if __name__=="__main__":
    main()
