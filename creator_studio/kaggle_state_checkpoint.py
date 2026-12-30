"""One-time private metadata checkpoint; no GPU, model weights or media uploads.

Preserves existing SQLite ledgers (including isolated validation ledgers) via
SQLite backup. It is deliberately not executable production authorization:
media, approved policy and fresh account-wide session proof remain required.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import tempfile
import zipfile

MAX_BYTES = 25_000_000
MAX_ENTRIES = 512
SLUG = "creator-studio-controller-state"
ARCHIVE = "controller-state.zip"
MANIFEST = "checkpoint-manifest.json"
META = {"story.json", "job.json", "graph.json", "manifest.json", "intake.json",
        "origin.json", "evidence.json", "agent-review.json", "single-pilot-dispatch-intent.json",
        "quota.json", "quota-retry.json", "kernel-metadata.json"}
TABLES = {"projects", "attempts", "config", "events"}


def _owned(path, root, directory=False):
    p = path.lstat()
    if (path.resolve() != path or not path.is_relative_to(root)
            or p.st_uid != os.getuid()
            or not (stat.S_ISDIR(p.st_mode) if directory else stat.S_ISREG(p.st_mode))
            or (not directory and p.st_nlink != 1)):
        raise ValueError("Unsafe checkpoint source")


def _check_content(data):
    # Reject credential material before archiving private job metadata.
    token = os.environ.get("KAGGLE_API_TOKEN", "")
    if (token and token.encode() in data) or re.search(rb"\b(?:kgat_|hf_)[A-Za-z0-9_-]{20,}", data):
        raise ValueError("Credential-like data in checkpoint source")


def _backup(source, target):
    conn = sqlite3.connect(source.as_uri()+"?mode=ro", uri=True, timeout=3)
    dest = sqlite3.connect(target)
    try:
        if conn.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("Existing ledger integrity check failed")
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not TABLES <= tables or conn.execute("PRAGMA user_version").fetchone()[0] not in (1,2):
            raise ValueError("Unrecognized existing ledger schema")
        conn.backup(dest)
        if dest.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("Checkpoint DB integrity check failed")
        return {"projects": dest.execute("SELECT COUNT(*) FROM projects").fetchone()[0],
                "attempts": dest.execute("SELECT COUNT(*) FROM attempts").fetchone()[0],
                "unresolved": dest.execute("SELECT COUNT(*) FROM attempts WHERE state NOT IN ('accepted','closed')").fetchone()[0]}
    finally:
        dest.close()
        conn.close()


def build(root, output):
    root, output = Path(root).absolute(), Path(output).absolute()
    _owned(root, root, directory=True)
    if output.exists() or output.is_relative_to(root):
        raise ValueError("Require new private staging directory outside source")
    output.mkdir(mode=0o700)
    # Every existing independent attempt history must stay represented; don't
    # flatten or silently merge the prior validation ledger into the main one.
    ledgers = [root]
    for child in sorted(root.iterdir()):
        if re.fullmatch(r"validation-[0-9a-f]{40}", child.name):
            _owned(child, root, directory=True)
            if not (child/"jobs.sqlite3").is_file():
                raise ValueError("Incomplete validation ledger")
            ledgers.append(child)
    entries, summaries = {}, []
    total = 0
    def add(archive, path, name):
        nonlocal total
        size = path.stat().st_size
        if size > MAX_BYTES-total or len(entries) >= MAX_ENTRIES or name in entries:
            raise ValueError("Checkpoint exceeds approved storage cap")
        data = path.read_bytes()
        if len(data) != size:
            raise ValueError("Checkpoint source changed")
        _check_content(data)
        if name.endswith(".json"):
            json.loads(data)
        archive.writestr(name, data)
        entries[name] = {"bytes":size,"sha256":hashlib.sha256(data).hexdigest()}
        total += size
    with tempfile.TemporaryDirectory(dir=output) as work, zipfile.ZipFile(output/ARCHIVE, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for base in ledgers:
            db = base/"jobs.sqlite3"
            _owned(db, root)
            if not 0 < db.stat().st_size <= MAX_BYTES:
                raise ValueError("Invalid existing DB size")
            dest = Path(work)/("ledger-"+str(len(summaries))+".sqlite3")
            summary = _backup(db,dest)
            relative = str(db.relative_to(root))
            add(archive,dest,relative)
            summaries.append({"db":relative,**summary})
        # Explicit names only. Never archive video, anchors, credentials, code,
        # caches, or unknown user files. Linked assets are reconciled separately.
        for base, dirs, files in os.walk(root, followlinks=False):
            b = Path(base)
            dirs[:] = sorted(d for d in dirs if d not in ("private-video","private-visual","kernel",".git","__pycache__")
                            and not (b/d).is_symlink())
            for name in sorted(files):
                if name not in META:
                    continue
                p = b/name
                _owned(p, root)
                add(archive,p,str(p.relative_to(root)))
    archive_path = output/ARCHIVE
    manifest = {"schema":1,"kind":"metadata_only_requires_asset_reconciliation",
                "dispatch_authorized":False,"archive_sha256":hashlib.sha256(archive_path.read_bytes()).hexdigest(),
                "entries":entries,"ledgers":summaries,"uncompressed_bytes":total}
    (output/MANIFEST).write_text(json.dumps(manifest,sort_keys=True,separators=(",",":")))
    if sum(f.stat().st_size for f in output.iterdir()) > MAX_BYTES:
        raise ValueError("Checkpoint exceeds approved cap")
    return manifest


def create_once(root, owner, cli):
    from .kaggle_api_observation import owned_refs
    from .kaggle_ltx25_adapter import ProviderError
    from .kaggle_readiness_probe import rows
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,49}", owner):
        raise ValueError("Invalid authorized owner")
    ref = owner+"/"+SLUG
    owned = owned_refs(cli._without_notice(cli._call("datasets","list","--mine","--csv","--page","1")))
    if any(x.split("/")[0] != owner for x in owned):
        raise ValueError("Wrong authenticated Kaggle account")
    if ref in owned:
        raise ValueError("State dataset already exists; reconcile, do not overwrite")
    try:
        cli._call("datasets","files",ref,"--csv","--page-size","1")
    except ProviderError as exc:
        if exc.category != "NOT_FOUND":
            raise
    else:
        raise ValueError("State dataset may exist; do not create duplicate")
    with tempfile.TemporaryDirectory(prefix="creator-state-") as tmp:
        stage = Path(tmp)/"checkpoint"
        manifest = build(root,stage)
        (stage/"dataset-metadata.json").write_text(json.dumps({
            "title":"Creator Studio Controller State","id":ref,
            "licenses":[{"name":"other"}],
            "description":"Private bounded production control metadata; no GPU authorization or media."}))
        if sum(f.stat().st_size for f in stage.iterdir()) > MAX_BYTES:
            raise ValueError("Checkpoint exceeds approved cap")
        # Only a single create request; absence of --public is the documented private default.
        try:
            cli._call("datasets","create","-p",str(stage),"--keep-tabular","--dir-mode","skip",timeout=120)
        except Exception:
            print("HOLD_DATASET_CREATE_ACK_UNKNOWN_DO_NOT_RETRY",flush=True)
            return False
        print("PRIVATE_STATE_CREATE_ACKNOWLEDGED",flush=True)
        print("CHECKPOINT_LEDGER_COUNT",len(manifest["ledgers"]),flush=True)
        print("CHECKPOINT_ATTEMPT_COUNT",sum(x["attempts"] for x in manifest["ledgers"]),flush=True)
        print("CHECKPOINT_UNRESOLVED_COUNT",sum(x["unresolved"] for x in manifest["ledgers"]),flush=True)
        print("CHECKPOINT_UPLOAD_BYTES",sum((stage/name).stat().st_size for name in (ARCHIVE,MANIFEST)),flush=True)
        try:
            inventory = rows(cli._without_notice(cli._call("datasets","files",ref+"/1","--csv","--page-size","20")),{"name","size"})
            seen = {r["name"]:r["size"] for r in inventory}
            if len(seen) != len(inventory) or any(seen.get(name)!=str((stage/name).stat().st_size) for name in (ARCHIVE,MANIFEST)):
                raise ValueError("Version metadata mismatch")
        except Exception:
            print("HOLD_VERSION_ONE_INVENTORY_PENDING_DO_NOT_RETRY_CREATE",flush=True)
            return False
        print("PRIVATE_CHECKPOINT_VERSION_ONE_METADATA_VERIFIED",flush=True)
        print("GPU_DISPATCH_DISABLED",flush=True)
        return True


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",required=True)
    p.add_argument("--owner",required=True)
    p.add_argument("--create-approved",action="store_true")
    args=p.parse_args()
    if not args.create_approved or Path("/dev/nvidia0").exists() or not os.environ.get("KAGGLE_API_TOKEN"):
        raise SystemExit("HOLD_CPU_ONLY_EXPLICIT_APPROVAL_AND_AUTH_REQUIRED")
    from .kaggle_ltx25_adapter import CLI
    try:
        success=create_once(args.root,args.owner,CLI())
    except Exception:
        raise SystemExit("HOLD_CHECKPOINT_PRECONDITION_FAILED_NO_RETRY") from None
    raise SystemExit(0 if success else 1)


if __name__=="__main__":
    main()
