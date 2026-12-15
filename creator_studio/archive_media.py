"""Conservative opt-in Internet Archive video acquisition."""
import re
from urllib.parse import quote, urlsplit
import requests
from .commons import HEADERS, LICENSES, relevance

MAX_BYTES = 80 * 1024 * 1024

def discover(query):
    # Escape Lucene syntax; use only bounded literal words.
    words = re.findall(r"[a-zA-Z0-9]+", query[:120])[:12]
    if not words:
        return []
    phrase = " ".join(words)
    r = requests.get("https://archive.org/advancedsearch.php", params={"q": 'mediatype:movies AND title:"'+phrase+'"', "fl[]":["identifier","title"],"rows":5,"output":"json"},headers=HEADERS,timeout=15,allow_redirects=False)
    if r.status_code != 200:
        return []
    out=[]
    for item in r.json().get("response",{}).get("docs",[])[:5]:
        ident=item.get("identifier","")
        if not isinstance(ident,str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}",ident) or ident in (".",".."):
            continue
        m=requests.get("https://archive.org/metadata/"+ident,headers=HEADERS,timeout=15,allow_redirects=False)
        if m.status_code != 200:
            continue
        data=m.json()
        meta=data.get("metadata",{})
        lic=meta.get("licenseurl","")
        author=meta.get("creator","")
        title=meta.get("title","")
        if not all(isinstance(v,str) and v.strip() for v in (lic,author,title)):
            continue
        lic=lic.replace("http://","https://",1).rstrip("/")+"/"
        if lic not in LICENSES or meta.get("access-restricted-item") or meta.get("rights") or relevance(query,title)<0.67:
            continue
        for f in data.get("files",[])[:200]:
            name=f.get("name","")
            if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9_. -]{1,180}\.mp4",name,re.I) or f.get("private"):
                continue
            try:
                size=int(f.get("size",0))
            except (TypeError,ValueError):
                continue
            if not 0<size<=MAX_BYTES:
                continue
            out.append(dict(url="https://archive.org/download/"+ident+"/"+quote(name,safe=""),source="https://archive.org/details/"+ident,photographer=author,title=title,license=LICENSES[lic],license_url=lic,provider="archive",kind="video"))
            break
    return out

def allowed(url):
    try:
        p=urlsplit(url)
        return p.scheme=="https" and p.netloc=="archive.org" and p.path.startswith("/download/") and not p.query and not p.fragment
    except (TypeError,ValueError):
        return False

def download(url,target):
    if not allowed(url):
        raise ValueError("Unapproved Archive URL")
    try:
        with requests.get(url,headers=HEADERS,stream=True,timeout=(10,30),allow_redirects=False) as r:
            if r.status_code!=200 or r.headers.get("Content-Type","").split(";")[0] not in ("video/mp4","application/octet-stream"):
                raise ValueError("Archive download unavailable or redirected")
            total=0
            with target.open("wb") as f:
                for chunk in r.iter_content(65536):
                    total+=len(chunk)
                    if total>MAX_BYTES:
                        raise ValueError("Archive clip too large")
                    f.write(chunk)
    except Exception:
        target.unlink(missing_ok=True)
        raise
