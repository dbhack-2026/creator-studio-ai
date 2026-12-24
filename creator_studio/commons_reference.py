"""Resolve exact, shot-bound Commons file pages through the official API only."""
import hashlib
import json
import logging
import re
from urllib.parse import unquote, urlsplit

import requests
from . import commons, web_handoff
from .visual_plan import STOP, contextual_rank, discovery_queries

log = logging.getLogger(__name__)
API = "https://commons.wikimedia.org/w/api.php"
MAX_LOOKUPS = 4
MAX_PER_SHOT = 2
MAX_RESPONSE = 256 * 1024
MAX_BYTES = 80 * 1024 * 1024


def file_title(url):
    """Only canonical file pages (including percent-encoded File:)."""
    if not isinstance(url, str) or len(url)>500 or any(ord(c)<33 for c in url):
        return None
    try:
        p=urlsplit(url)
        if p.scheme!="https" or p.netloc!="commons.wikimedia.org" or p.query or p.fragment or not p.path.startswith("/wiki/"):
            return None
        title=unquote(p.path[6:],errors="strict").replace("_"," ")
        if not title.startswith("File:") or not re.fullmatch(r"[^/\\|#?%\x00-\x1f]{1,240}\.(?:webm|mp4|ogv|ogg)",title[5:],re.I):
            return None
        return title
    except (ValueError, UnicodeError):
        return None


# Observed on the official imageinfo original URLs, not permission to
# accept general query strings. Do not forward even these tracking fields.
ORIGINAL_TRACKING = {
    "utm_source=commons.wikimedia.org",
    "utm_campaign=imageinfo",
    "utm_content=original",
}


def original_url(url, title):
    """Return only the canonical query-free original or None.

    Recognize the exact official tracking tuple, in any order. Reject any
    duplicated, encoded, missing or extra argument rather than normalize
    arbitrary parameters. Only the exact validated path is downloaded.
    """
    if not isinstance(url, str) or len(url)>1500 or any(ord(c)<33 for c in url):
        return None
    if not commons.allowed(url):
        return None
    try:
        p=urlsplit(url)
        if p.fragment:
            return None
        if "?" in url:
            fields=p.query.split("&")
            if len(fields)!=3 or set(fields)!=ORIGINAL_TRACKING:
                return None
        parts=p.path.split("/")
        if len(parts)!=6 or not re.fullmatch(r"[a-f0-9]",parts[3]) or not re.fullmatch(r"[a-f0-9]{2}",parts[4]):
            return None
        filename=unquote(parts[5],errors="strict")
        # MediaWiki storage uses the first two hex digits of the filename MD5.
        # This is a path-identity check only; SHA-1/SHA-256 verify content.
        shard=hashlib.md5(filename.encode("utf-8"),usedforsecurity=False).hexdigest()[:2]
        if parts[3]!=shard[0] or parts[4]!=shard or filename.replace("_"," ")!=title[5:]:
            return None
        return p._replace(query="",fragment="").geturl()
    except (ValueError, UnicodeError):
        return None


def reject(reason):
    log.warning("Commons exact reference rejected: %s",reason)
    return None


def resolve(source):
    """Metadata from a search result never authorizes download; fresh API evidence does."""
    title=file_title(source)
    if not title:
        return reject("invalid_page")
    with requests.get(API,params={"action":"query","format":"json","formatversion":2,
                      "titles":title,"prop":"imageinfo","iiprop":"url|mime|size|sha1|extmetadata",
                      "iiextmetadatafilter":"Artist|LicenseUrl|Restrictions|ImageDescription"},
                      headers=commons.HEADERS,timeout=(5,8),stream=True,allow_redirects=False) as response:
        if response.status_code!=200:
            return reject("metadata_http")
        payload=bytearray()
        for chunk in response.iter_content(16384):
            payload.extend(chunk)
            if len(payload)>MAX_RESPONSE:
                return reject("metadata_size")
    pages=json.loads(payload).get("query",{}).get("pages",[])
    if len(pages)!=1:
        return reject("page_count")
    return verified_page(pages[0],title)


def verified_page(page,title):
    """Strict identity/rights checks shared with fresh official search responses."""
    if page.get("ns")!=6 or page.get("title","").replace("_"," ")!=title or page.get("missing") or page.get("invalid"):
        return reject("page_identity")
    infos=page.get("imageinfo",[])
    if len(infos)!=1:
        return reject("file_info")
    info=infos[0]
    meta=info.get("extmetadata",{})
    license_url=commons.canonical_license_url(meta.get("LicenseUrl",{}).get("value",""))
    artist=commons.metadata_text(meta.get("Artist",{}).get("value",""))
    if not license_url or not artist or meta.get("Restrictions",{}).get("value"):
        return reject("rights_metadata")
    if info.get("mime") not in ("video/webm","video/mp4","video/ogg","application/ogg"):
        return reject("mime")
    size,w,h=(info.get(k) for k in ("size","width","height"))
    if not all(type(x) is int for x in (size,w,h)) or not 0<size<=MAX_BYTES or not 480<=min(w,h)<=max(w,h)<=3840:
        return reject("dimensions_or_size")
    url=info.get("url","")
    sha=info.get("sha1","")
    canonical_source=info.get("descriptionurl","")
    # Use the same API source identity as broad Commons discovery to avoid repeats.
    url=original_url(url,title)
    if not url or file_title(canonical_source)!=title:
        return reject("download_identity")
    # MediaWiki imageinfo provides the hexadecimal SHA-1 of the original.
    if not isinstance(sha,str) or not re.fullmatch(r"[a-f0-9]{40}",sha):
        return reject("checksum_metadata")
    return {"provider":"commons","kind":"video","url":url,
            "source":canonical_source,
            "title":title,"description":commons.metadata_text(meta.get("ImageDescription",{}).get("value","")),
            "photographer":artist,"license":commons.LICENSES[license_url],"license_url":license_url,
            "acquisition":"commons_exact_reference","rights_review":"provider_metadata",
            "provider_sha1":sha,"asset_bytes":size}


def download_verified(match,target):
    """Verify actual bytes before any FFmpeg probe; retain SHA-256 for provenance."""
    commons.download(match["url"],target,video=True,expected_bytes=match["asset_bytes"])
    try:
        if target.stat().st_size!=match["asset_bytes"]:
            raise ValueError("Reference size changed")
        sha1,sha256=hashlib.sha1(),hashlib.sha256()
        with target.open("rb") as stream:
            for block in iter(lambda:stream.read(1024*1024),b""):
                sha1.update(block)
                sha256.update(block)
        if sha1.hexdigest()!=match["provider_sha1"]:
            raise ValueError("Reference checksum changed")
        match["asset_sha256"]=sha256.hexdigest()
    except Exception:
        target.unlink(missing_ok=True)
        raise


class ReferenceDiscovery:
    def __init__(self, items):
        self.items=[(item.get("shot_key"),item.get("source")) for item in items
                    if isinstance(item,dict) and item.get("status")=="reference_only" and file_title(item.get("source"))]
        self.remaining=MAX_LOOKUPS
        self.remaining_bytes=MAX_BYTES
        self.seen=set()

    def discover(self,query,narration):
        key=web_handoff.shot_key(query,narration)
        matches=[]
        count=0
        for item_key,source in self.items:
            title=file_title(source)
            if item_key!=key or title in self.seen:
                continue
            if count>=MAX_PER_SHOT or self.remaining<=0:
                break
            self.seen.add(title)
            self.remaining-=1
            count+=1
            try:
                item=resolve(source)
                if item and item["asset_bytes"]<=self.remaining_bytes:
                    self.remaining_bytes-=item["asset_bytes"]
                    item["shot_key"]=key
                    matches.append(item)
            except (requests.RequestException, ValueError, TypeError, KeyError, AttributeError) as exc:
                log.warning("Commons exact reference failed: %s",type(exc).__name__)
        log.warning("Commons exact references: %d accepted from %d lookups",len(matches),count)
        return matches


def _action_rank(items, query, narration, action):
    """Prefer observable action metadata before spending the two reservations.

    A bounded English inflection heuristic is retrieval-only, not semantic
    clearance. Preserve the previous contextual order for ties. Subject
    eligibility is checked separately and the original pixel gate is intact.
    """
    ordered = contextual_rank(items, query, narration)
    filler = STOP | {"a", "an", "the", "of", "in", "on", "and", "with",
                     "for", "to", "context", "overview", "detail", "scene"}
    def words(text):
        return [w for w in re.findall(r"[a-z]+", text.casefold())
                if len(w) >= 4 and w not in filler]
    def forms(word):
        result = {word}
        for suffix in ("s", "es", "ed", "ing"):
            if word.endswith(suffix) and len(word)-len(suffix) >= 3:
                root = word[:-len(suffix)]
                result.update((root, root+"e"))
        return result
    wanted = [forms(w) for w in words(action)]
    if not wanted:
        return ordered
    def coverage(text):
        # Do not boost explicitly negative descriptions. The independent
        # gate still evaluates every downloaded candidate.
        if re.search(r"\b(?:not|never|without|no)\b", text, re.I):
            return 0
        observed = set().union(*(forms(w) for w in words(text)))
        return sum(bool(group & observed) for group in wanted)
    def score(item):
        title = item.get("title", "")
        description = item.get("description", "")
        return coverage(title+" "+description), coverage(title)
    return sorted(ordered, key=score, reverse=True)


class VerifiedVideoSearch:
    """Bounded category-independent official video search, local opt-in.

    Unlike category membership, actual LicenseUrl decides eligibility. Reuse
    strict original identity, byte hash and probe rules from exact references.
    A render-wide conservative reservation includes even rejected downloads.
    """
    MAX_SEARCHES = 12
    MAX_RESULTS = 16
    MAX_PER_SEARCH = 2
    MAX_SECONDARY_BYTES = 16 * 1024 * 1024

    def __init__(self):
        self.remaining = self.MAX_SEARCHES
        self.remaining_bytes = MAX_BYTES
        self.seen = set()
        self._primary = None

    @staticmethod
    def _structured_query(subject, action, setting):
        anchor = " ".join(re.findall(r"[^\W_]+", subject[:60]))
        base = set(anchor.casefold().split())
        filler = STOP | {"a", "an", "the", "of", "in", "on", "and", "with",
                         "for", "to", "context", "overview", "detail", "scene"}
        extras = [word.casefold() for word in re.findall(r"[^\W_]+", action + " " + setting)
                  if word.casefold() not in base | filler and len(word) > 2]
        return anchor, " ".join([anchor, *list(dict.fromkeys(extras))[:3]])

    def discover(self, query, narration, *, subject=None, action="", setting="",
                 future_shots=0, defer_retry=False):
        """Use structured intent for retrieval only; full query binds the shot."""
        anchor, expression = (self._structured_query(subject, action, setting)
                              if subject else (query, query))
        if not anchor:
            return []
        matches = self._discover(query, narration, expression, anchor, action=action) if subject else self._discover(query, narration, expression, anchor)
        if defer_retry:
            # Only the immediately preceding primary is eligible for a retry.
            self._primary = (web_handoff.shot_key(query, narration), bool(matches))
        elif subject and not matches and expression != anchor and self.remaining > max(0, future_shots):
            matches = self._discover(query, narration, anchor, anchor, action=action)
        return matches

    def retry(self, query, narration, *, subject=None, action="", setting="",
              future_shots=0):
        """One lazy alternate after the first provider is exhausted.

        Reserve a primary search for each remaining scene where possible.
        For legacy scenes prioritize actual rejections over empty searches.
        Search text changes, but original acceptance criteria do not.
        """
        primary, self._primary = self._primary, None
        if (primary is None or primary[0] != web_handoff.shot_key(query, narration)
                or self.remaining <= max(0, future_shots) or self.remaining_bytes <= 0):
            return []
        if subject:
            anchor, initial = self._structured_query(subject, action, setting)
            expression = anchor
        else:
            if not primary[1]:
                return []
            variants = discovery_queries(query, narration)
            if len(variants) < 2:
                return []
            anchor, initial, expression = query, query, variants[1]
        # Refuse duplicate requests after the same sanitization/truncation.
        normalize = lambda text: " ".join(re.findall(r"[^\W_]+", text[:90])).casefold()
        if not normalize(expression) or normalize(expression) == normalize(initial):
            return []
        matches = self._discover(query, narration, expression, anchor, action=action) if subject else self._discover(query, narration, expression, anchor)
        for match in matches:
            match["discovery_category"] = "verified_search_retry"
        return matches

    def discover_secondary(self, query, narration, *, subject, action="", setting="",
                           future_shots=0, excluded_sources=()):
        """One optional B-roll search in the existing primary reservation budget.

        Preserve a search for each future primary scene and do not change
        the lazy primary retry state. Skip reserved source identities before
        bytes are reserved; never retry the optional search.
        """
        if self.remaining <= max(0,future_shots) or self.remaining_bytes <= 0 or not subject:
            return []
        anchor,expression=self._structured_query(subject,action,setting)
        if not anchor:
            return []
        # Keep at least half of currently unreserved bytes for future primary
        # scenes. The optional lookup cannot reserve more than 16 MiB.
        optional_bytes=min(self.MAX_SECONDARY_BYTES,self.remaining_bytes//2 if future_shots else self.remaining_bytes)
        if optional_bytes <= 0:
            return []
        matches=self._discover(query,narration,expression,anchor,action=action,
                               excluded_sources=excluded_sources,reservation_bytes=optional_bytes)
        for match in matches:
            match["discovery_category"]="verified_secondary_search"
        return matches

    def _discover(self, query, narration, expression, anchor, *, action="", excluded_sources=(), reservation_bytes=None):
        if self.remaining <= 0 or self.remaining_bytes <= 0:
            return []
        expression = " ".join(re.findall(r"[^\W_]+", expression[:90]))
        if not expression:
            return []
        self.remaining -= 1
        try:
            with requests.get(API, params={
                "action":"query","format":"json","formatversion":2,
                "generator":"search","gsrsearch":expression+" filetype:video",
                "gsrnamespace":6,"gsrlimit":self.MAX_RESULTS,"prop":"imageinfo",
                "iiprop":"url|mime|size|sha1|extmetadata",
                "iiextmetadatafilter":"Artist|LicenseUrl|Restrictions|ImageDescription"},
                headers=commons.HEADERS,timeout=(5,8),stream=True,allow_redirects=False) as response:
                if response.status_code != 200:
                    return []
                payload=bytearray()
                for block in response.iter_content(16384):
                    payload.extend(block)
                    if len(payload)>MAX_RESPONSE:
                        return []
            pages=json.loads(payload).get("query",{}).get("pages",[])
            if not isinstance(pages,list):
                return []
            eligible=[]
            excluded_titles={title for source in excluded_sources if (title:=file_title(source))}
            rejected = {"metadata": 0, "subject": 0, "budget_or_seen": 0}
            for page in pages[:self.MAX_RESULTS]:
                try:
                    title=page.get("title","")
                    if not isinstance(title,str) or title in self.seen:
                        continue
                    # No inferred rights or URLs from title/search rank.
                    match=verified_page(page,title)
                    if not match:
                        rejected["metadata"] += 1
                        continue
                    if match["source"] in excluded_sources or title in excluded_titles:
                        rejected["budget_or_seen"] += 1
                        continue
                    if commons.relevance(anchor,title)<=0 or commons.relevance(anchor,title+" "+match["description"])<1.0:
                        rejected["subject"] += 1
                        continue
                    eligible.append(match)
                except (ValueError,TypeError,KeyError,AttributeError):
                    continue
            accepted=[]
            allowance=self.remaining_bytes if reservation_bytes is None else min(self.remaining_bytes,reservation_bytes)
            for match in _action_rank(eligible,query,narration,action):
                title=match["title"]
                if title in self.seen or match["asset_bytes"]>min(self.remaining_bytes,allowance):
                    rejected["budget_or_seen"] += 1
                    continue
                self.seen.add(title)
                self.remaining_bytes-=match["asset_bytes"]
                allowance-=match["asset_bytes"]
                match["shot_key"]=web_handoff.shot_key(query,narration)
                match["discovery_category"]=("structured_intent_verified_search" if anchor != query
                                             else "all_supported_rights_verified_search")
                accepted.append(match)
                if len(accepted)>=self.MAX_PER_SEARCH:
                    break
            log.warning("Commons verified search: %d eligible, %d reserved; rejected=%s",len(eligible),len(accepted),rejected)
            return accepted
        except (requests.RequestException,ValueError,TypeError,KeyError,AttributeError):
            log.warning("Commons verified search failed")
            return []

