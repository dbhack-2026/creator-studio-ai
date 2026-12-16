"""Offline extraction of public-page media references. No network or downloads.
Callers supply HTML from an authorized fetch; unknown rights remain reference-only.
"""
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

MAX_HTML = 512_000
MAX_REFERENCES = 40

def safe_reference(base, value):
    try:
        url = urljoin(base, value)
        p = urlsplit(url)
        if p.scheme != "https" or not p.hostname or p.username or p.password:
            return None
        return p._replace(fragment="").geturl()
    except ValueError:
        return None

class MediaParser(HTMLParser):
    def __init__(self, page):
        super().__init__(convert_charrefs=True)
        self.page = page
        self.items = []
        self.seen = set()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        kind = None
        value = None
        if tag == "img":
            kind, value = "image", a.get("src")
        elif tag == "video":
            kind, value = "video", a.get("src")
        elif tag == "source" and (a.get("type") or "").startswith("video/"):
            kind, value = "video", a.get("src")
        elif tag == "meta":
            key = a.get("property") or a.get("name")
            if key in ("og:image", "og:image:secure_url", "twitter:image"):
                kind, value = "image", a.get("content")
            elif key in ("og:video", "og:video:secure_url"):
                kind, value = "video", a.get("content")
        if not value or len(self.items) >= MAX_REFERENCES:
            return
        url = safe_reference(self.page, value)
        if not url or url in self.seen:
            return
        self.seen.add(url)
        self.items.append({"url": url, "source": self.page, "kind": kind,
                           "title": (a.get("alt") or a.get("title") or "")[:300],
                           "provider": "public_web", "license": None,
                           "reference_only": True})

def extract_references(page, html):
    """Return bounded, deduplicated references; never grant download permission."""
    if not safe_reference(page, page):
        raise ValueError("Expected HTTPS source page")
    parser = MediaParser(page)
    parser.feed(html[:MAX_HTML])
    parser.close()
    return parser.items
