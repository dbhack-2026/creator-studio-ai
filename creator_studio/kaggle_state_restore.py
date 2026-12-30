"""CPU-only verification and isolated recovery of a pinned, extracted checkpoint.

Kaggle web uploads unpack ZIPs into controller-state/. This path deliberately
never invokes a provider, mutates a live ledger or grants dispatch permission.
"""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
import stat

from .kaggle_state_checkpoint import MAX_BYTES, MAX_ENTRIES, META, MANIFEST, TABLES

HEX = re.compile(r"[0-9a-f]{64}")
VALIDATION = re.compile(r"validation-[0-9a-f]{40}")


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate checkpoint JSON key")
        result[key] = value
    return result


def _json(data):
    return json.loads(data, object_pairs_hook=_pairs)


def _path(name):
    if not isinstance(name, str) or not name or len(name) > 512:
        raise ValueError("Invalid checkpoint path")
    p = PurePosixPath(name)
    if (p.is_absolute() or p.as_posix() != name or not p.parts
            or any(not re.fullmatch(r"[A-Za-z0-9_.-]+", s) or s in (".", "..") for s in p.parts)):
        raise ValueError("Unsafe checkpoint path")
    return p


def _plain(path, directory=False):
    info = path.lstat()
    if path.resolve() != path or not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)):
        raise ValueError("Unexpected checkpoint file type or symlink")
    return info


def _read(path, limit):
    info = _plain(path)
    if not 0 <= info.st_size <= limit:
        raise ValueError("Checkpoint size exceeds limit")
    with path.open("rb") as file:
        data = file.read(limit + 1)
    if len(data) != info.st_size or len(data) > limit:
        raise ValueError("Checkpoint file changed or exceeds limit")
    return data


def _summary(path):
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro&immutable=1", uri=True, timeout=3)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if (not TABLES <= tables or db.execute("PRAGMA user_version").fetchone()[0] not in (1, 2)
                or db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
                or db.execute("PRAGMA foreign_key_check").fetchone() is not None
                or db.execute("SELECT value FROM config WHERE key='video_root'").fetchone() is None):
            raise ValueError("Recovered ledger integrity, linkage or schema failed")
        return {"projects": db.execute("SELECT COUNT(*) FROM projects").fetchone()[0],
                "attempts": db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0],
                "unresolved": db.execute("SELECT COUNT(*) FROM attempts WHERE state NOT IN ('accepted','closed')").fetchone()[0]}


def restore_extracted(source, destination, *, manifest_sha256):
    """Copy exact allowlisted bytes to a NEW owner-only root; never authorize use."""
    source, destination = Path(source).absolute(), Path(destination).absolute()
    if not isinstance(manifest_sha256,str) or not HEX.fullmatch(manifest_sha256):
        raise ValueError("Require independently pinned manifest SHA-256")
    _plain(source, directory=True)
    if (destination.exists() or destination.is_symlink() or destination.is_relative_to(source)
            or destination.parent.resolve() != destination.parent):
        raise ValueError("Require a new isolated destination outside source")
    if {p.name for p in source.iterdir()} != {MANIFEST, "controller-state"}:
        raise ValueError("Unexpected extracted dataset layout")
    raw = _read(source/MANIFEST, MAX_BYTES)
    if _digest(raw) != manifest_sha256:
        raise ValueError("Checkpoint manifest digest mismatch")
    m = _json(raw)
    if (not isinstance(m,dict) or set(m) != {"schema","kind","dispatch_authorized","archive_sha256","entries","ledgers","uncompressed_bytes"}
            or type(m["schema"]) is not int or m["schema"] != 1
            or m["kind"] != "metadata_only_requires_asset_reconciliation" or m["dispatch_authorized"] is not False
            or not isinstance(m["archive_sha256"],str) or not HEX.fullmatch(m["archive_sha256"])):
        raise ValueError("Invalid checkpoint manifest or dispatch flag")
    entries, ledgers = m["entries"], m["ledgers"]
    if (not isinstance(entries,dict) or not 1 <= len(entries) <= MAX_ENTRIES
            or not isinstance(ledgers,list) or not ledgers or len(ledgers)>MAX_ENTRIES
            or type(m["uncompressed_bytes"]) is not int or not 0 < m["uncompressed_bytes"] <= MAX_BYTES-len(raw)):
        raise ValueError("Checkpoint limits invalid")
    declared_dbs = {}
    for item in ledgers:
        if not isinstance(item,dict) or set(item) != {"db","projects","attempts","unresolved"}:
            raise ValueError("Invalid ledger inventory")
        p = _path(item["db"])
        if (p.name != "jobs.sqlite3" or not (len(p.parts)==1 or len(p.parts)==2 and VALIDATION.fullmatch(p.parts[0]))
                or item["db"] in declared_dbs or any(type(item[k]) is not int or item[k]<0 for k in ("projects","attempts","unresolved"))
                or item["unresolved"]>item["attempts"]):
            raise ValueError("Invalid or duplicate ledger entry")
        declared_dbs[item["db"]] = {k:item[k] for k in ("projects","attempts","unresolved")}
    if "jobs.sqlite3" not in declared_dbs or not set(declared_dbs) <= set(entries):
        raise ValueError("Required ledger missing")
    expected_dirs=set()
    total=0
    for name, info in entries.items():
        p=_path(name)
        if name not in declared_dbs and (p.name not in META or any(s in ("private-video","private-visual","kernel",".git","__pycache__") for s in p.parts[:-1])):
            raise ValueError("Unapproved checkpoint entry")
        if (not isinstance(info,dict) or set(info)!={"bytes","sha256"} or type(info["bytes"]) is not int
                or not 0 <= info["bytes"] <= MAX_BYTES-total or not isinstance(info["sha256"],str) or not HEX.fullmatch(info["sha256"])):
            raise ValueError("Invalid checkpoint entry metadata")
        total += info["bytes"]
        expected_dirs.update(parent.as_posix() for parent in p.parents if parent.as_posix() != ".")
    if total != m["uncompressed_bytes"]:
        raise ValueError("Checkpoint size reconciliation failed")
    tree=source/"controller-state"
    _plain(tree,directory=True)
    actual=set()
    for base, dirs, files in os.walk(tree, followlinks=False):
        base=Path(base)
        for d in dirs:
            path=base/d
            _plain(path,directory=True)
            if path.relative_to(tree).as_posix() not in expected_dirs:
                raise ValueError("Unexpected checkpoint directory")
        for f in files:
            path=base/f
            _plain(path)
            name=path.relative_to(tree).as_posix()
            if name not in entries or name in actual:
                raise ValueError("Unexpected checkpoint file")
            actual.add(name)
    if actual != set(entries):
        raise ValueError("Incomplete checkpoint inventory")
    # Stage bounded data only after validating the full inventory and hashes.
    data={}
    for name, info in entries.items():
        value=_read(tree/name,info["bytes"])
        if len(value)!=info["bytes"] or _digest(value)!=info["sha256"]:
            raise ValueError("Checkpoint entry digest mismatch")
        if name.endswith(".json"):
            _json(value)
        data[name]=value
    destination.mkdir(mode=0o700)
    try:
        for name, value in data.items():
            path=destination/name
            path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
            with os.fdopen(fd,"wb") as file:
                file.write(value)
        for name, declared in declared_dbs.items():
            if _summary(destination/name) != declared:
                raise ValueError("Recovered ledger count mismatch")
    except BaseException:
        shutil.rmtree(destination)
        raise
    return {"state":"metadata_recovered_requires_asset_reconciliation", "dispatch_authorized":False,
            "file_count":len(entries),"bytes":total,"ledger_count":len(ledgers),
            "attempt_count":sum(item["attempts"] for item in ledgers),"unresolved_count":sum(item["unresolved"] for item in ledgers)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",required=True)
    parser.add_argument("--destination",required=True)
    parser.add_argument("--manifest-sha256",required=True)
    args=parser.parse_args()
    if Path("/dev/nvidia0").exists():
        raise SystemExit("HOLD_CPU_ONLY")
    try:
        result=restore_extracted(args.source,args.destination,manifest_sha256=args.manifest_sha256)
    except Exception:
        raise SystemExit("HOLD_CHECKPOINT_RESTORE_VERIFICATION_FAILED") from None
    print(json.dumps(result,sort_keys=True))

if __name__=="__main__":
    main()
