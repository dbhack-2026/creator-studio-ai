"""Local, opt-in acquisition of explicitly reviewed Mixkit references.

No discovery, browser automation, or renderer-side network access. A review
attests per-item restrictions; fresh provider HTML must confirm free licensing
and the exact official 1080p route. Unknown rights never enter the handoff.
"""
import argparse
import hashlib
import json
import re
import shutil
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, HTTPRedirectHandler, build_opener

from . import web_handoff

LICENSE = "Mixkit Stock Video Free License"
LICENSE_URL = web_handoff.RIGHTS[LICENSE][1]
MAX_HTML = 512 * 1024
MAX_ITEMS = 4
MAX_TOTAL = web_handoff.MAX_BYTES
MAX_SECONDS = 120


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Page(HTMLParser):
    def __init__(self, item_id):
        super().__init__(convert_charrefs=True)
        self.route = f"/free-stock-video/download/{item_id}/?context=sidebar&type=1080p"
        self.item_id = item_id
        self.free = 0
        self.other_license = False
        self.routes = 0
        self.download = []
        self.in_license = False
        self.label = ""

    def handle_starttag(self, tag, attrs):
        # Duplicated security-sensitive attributes are ambiguous.
        values = dict(attrs)
        if len(values) != len(attrs):
            return
        if tag == "a" and ("data-license" in values or
                           (values.get("href") or "").startswith("/license/#video")):
            if values.get("data-license") == "videoFree" and values.get("href") == "/license/#videoFree":
                self.in_license = True
                self.label = ""
            else:
                self.other_license = True
        if tag == "input" and values.get("type") == "radio" and values.get("value") == self.route:
            self.routes += 1
        if "data-download--modal-url-value" in values:
            self.download.append((values.get("data-download--modal-url-value"),
                                  values.get("data-download--modal-item-id-value"),
                                  values.get("data-download--modal-item-resolution-value")))

    def handle_data(self, data):
        if self.in_license:
            self.label += data

    def handle_endtag(self, tag):
        if tag == "a" and self.in_license:
            if " ".join(self.label.split()) == LICENSE:
                self.free += 1
            self.in_license = False


def read_item(item):
    if not isinstance(item, dict) or item.get("status") != "reviewed_reference":
        raise ValueError("Explicit review required")
    if item.get("restrictions_cleared") is not True or item.get("license") != LICENSE or item.get("license_url") != LICENSE_URL:
        raise ValueError("Clear per-item rights required")
    source = item.get("source")
    if not web_handoff.source_allowed(source, LICENSE, LICENSE_URL) or any(ord(c) < 33 for c in source):
        raise ValueError("Invalid source identity")
    item_id = source.rsplit("-", 1)[1][:-1]
    if not re.fullmatch(r"[1-9][0-9]{0,9}", item_id):
        raise ValueError("Invalid item ID")
    for key, limit in (("query", 300), ("narration", 2000), ("creator", 200), ("title", 300)):
        if not isinstance(item.get(key), str) or not 0 < len(item[key].strip()) <= limit:
            raise ValueError("Missing or oversized " + key)
    if "sha256" in item and not (isinstance(item["sha256"], str) and re.fullmatch(r"[a-f0-9]{64}", item["sha256"])):
        raise ValueError("Invalid expected checksum")
    return item_id


def fetch(url, mime, limit, deadline, output=None):
    """Stream under byte/time limits; HTTP redirects and content encodings fail closed."""
    if time.monotonic() >= deadline:
        raise ValueError("Acquisition deadline exceeded")
    request = Request(url, headers={"User-Agent": "CreatorStudio-local-review/1.0", "Accept-Encoding": "identity"})
    with build_opener(NoRedirect()).open(request, timeout=15) as response:
        if response.status != 200 or response.headers.get_content_type() != mime:
            raise ValueError("Unexpected HTTP status or media type")
        if response.headers.get("Content-Encoding", "identity").lower() != "identity":
            raise ValueError("Unexpected content encoding")
        sizes = response.headers.get_all("Content-Length", [])
        expected = None
        if sizes:
            if len(sizes) != 1 or not re.fullmatch(r"[0-9]+", sizes[0]):
                raise ValueError("Ambiguous response size")
            expected = int(sizes[0])
            if not 0 < expected <= limit:
                raise ValueError("Response exceeds byte budget")
        data, count, digest = bytearray(), 0, hashlib.sha256()
        while True:
            if time.monotonic() >= deadline:
                raise ValueError("Acquisition deadline exceeded")
            # read1 avoids waiting for a full buffer on a slow response.
            block = response.read1(min(65536, limit - count + 1))
            if not block:
                break
            count += len(block)
            if count > limit:
                raise ValueError("Response exceeds byte budget")
            if output is None:
                data.extend(block)
            else:
                output.write(block)
                digest.update(block)
        if time.monotonic() >= deadline or not count or (expected is not None and count != expected):
            raise ValueError("Incomplete or expired response")
    return bytes(data) if output is None else (count, digest.hexdigest())


def acquire(items, destination):
    """All-or-nothing handoff in a new directory, never writes into an existing one."""
    if not isinstance(items, list) or not 0 < len(items) <= MAX_ITEMS:
        raise ValueError("Expected one to four reviewed items")
    ids = [read_item(item) for item in items]
    if len(set(ids)) != len(ids):
        raise ValueError("Repeated source")
    destination = Path(destination)
    destination.mkdir(mode=0o700)
    deadline = time.monotonic() + MAX_SECONDS
    remaining = MAX_TOTAL
    approved = []
    try:
        for item, item_id in zip(items, ids):
            page = Page(item_id)
            page.feed(fetch(item["source"], "text/html", MAX_HTML, deadline).decode("utf-8"))
            page.close()
            if page.free != 1 or page.other_license or page.routes != 1:
                raise ValueError("Free license or official 1080p route not confirmed")
            modal = Page(item_id)
            modal.feed(fetch("https://mixkit.co" + page.route, "text/html", MAX_HTML, deadline).decode("utf-8"))
            modal.close()
            expected_url = f"https://assets.mixkit.co/videos/{item_id}/{item_id}-1080.mp4"
            if modal.download != [(expected_url, item_id, "1080p")]:
                raise ValueError("Official download identity not confirmed")
            filename = f"mixkit-{item_id}.mp4"
            with (destination / filename).open("xb") as stream:
                count, digest = fetch(modal.download[0][0], "video/mp4", remaining, deadline, stream)
            if item.get("sha256", digest) != digest:
                raise ValueError("Reviewed checksum changed")
            remaining -= count
            approved.append({"status": "operator_reviewed", "source": item["source"], "license": LICENSE,
                             "license_url": LICENSE_URL, "creator": item["creator"], "title": item["title"],
                             "restrictions_cleared": True, "acquisition": "official_download",
                             "shot_key": web_handoff.shot_key(item["query"], item["narration"]),
                             "sha256": digest, "file": filename, "bytes": count})
        manifest = destination / "handoff.json"
        manifest.write_text(json.dumps({"version": 1, "items": approved}, indent=2), encoding="utf-8")
        if len(web_handoff.load_handoff(manifest)) != len(approved):
            raise ValueError("Handoff validation failed")
        return manifest
    except BaseException:
        shutil.rmtree(destination)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("review", type=Path, help="Local v1 review manifest with reviewed_reference entries")
    parser.add_argument("destination", type=Path, help="New local directory (not an existing cache)")
    args = parser.parse_args()
    print(acquire(web_handoff.read_manifest(args.review), args.destination))


if __name__ == "__main__":
    main()
