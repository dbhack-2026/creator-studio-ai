"""Persistent admission controls; not a cloud billing guarantee."""
import os
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def bounded_int(name, default, low, high):
    value = int(os.getenv(name, str(default)))
    if not low <= value <= high:
        raise ValueError(f"{name} must be {low}–{high}")
    return value


def cloud_mode():
    return os.getenv("CREATOR_CLOUD", "0") == "1"


def reserve(root: Path, kind: str, limit: int) -> None:
    day = datetime.now(timezone.utc).date().isoformat()
    with sqlite3.connect(root / "quota.sqlite3", timeout=10) as db:
        db.execute("CREATE TABLE IF NOT EXISTS quota(day TEXT, kind TEXT, used INTEGER, PRIMARY KEY(day,kind))")
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT used FROM quota WHERE day=? AND kind=?", (day,kind)).fetchone()
        if row and row[0] >= limit:
            raise RuntimeError(f"Daily {kind} limit reached")
        db.execute("INSERT INTO quota VALUES(?,?,1) ON CONFLICT(day,kind) DO UPDATE SET used=used+1",(day,kind))


def storage_check(root: Path) -> None:
    cap = bounded_int("CREATOR_DATA_MB", 4096, 512, 16384) * 1024**2
    used=0
    for p in root.rglob("*"):
        try:
            if p.is_file() and not p.is_symlink():
                used += p.stat().st_size
        except FileNotFoundError:
            # A completed job may delete intermediate files during admission.
            continue
    # Admission guard; in-flight files can still grow. Dedicated disk is recommended.
    if used >= cap or shutil.disk_usage(root).free < 1024**3:
        raise RuntimeError("Storage limit reached; archive outputs or free disk space")


def admit(root: Path, spec: dict):
    if not cloud_mode():
        return
    if len(spec["scenes"]) > 12 or sum(len(s["narration"].split()) for s in spec["scenes"]) > 240:
        raise ValueError("Cloud limit: 12 scenes and 240 words")
    if spec["tts"] == "kokoro" and os.getenv("CREATOR_ENABLE_KOKORO","0") != "1":
        raise ValueError("Kokoro not enabled on this server")
    storage_check(root)
    reserve(root,"renders",bounded_int("CREATOR_DAILY_RENDERS",3,1,12))


def stock_admit(root: Path):
    if cloud_mode():
        storage_check(root)
        reserve(root,"stock",bounded_int("CREATOR_DAILY_STOCK",40,1,100))


def clean_intermediates(folder: Path):
    keep={"spec.json","status.json","result.json","final.mp4","captions.srt"}
    for p in folder.iterdir():
        if p.is_file() and p.name not in keep:
            p.unlink(missing_ok=True)
