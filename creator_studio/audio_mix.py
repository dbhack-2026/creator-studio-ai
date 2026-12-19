"""Local-only operator supplied music, mixed under narration."""
from pathlib import Path
import json

# Reserve codec headroom; measured post-encode acceptance is unchanged.
MASTER_FILTER = "loudnorm=I=-16:TP=-3:LRA=11"

def music_config(root):
    root = Path(root).resolve()
    meta = json.loads((root/"music.json").read_text(encoding="utf-8"))
    path = (root/meta["file"]).resolve()
    if not path.is_relative_to(root) or path.suffix.lower() not in {".wav",".mp3",".flac"} or not path.is_file() or path.stat().st_size > 30*1024*1024:
        raise ValueError("Invalid music file")
    if meta.get("license") not in {"original","CC0","CC-BY-4.0"} or not meta.get("source") or not meta.get("photographer"):
        raise ValueError("Music attribution required")
    return path, {k:meta[k] for k in ("license","source","photographer")}

def mix_filter(seconds):
    fade = min(1.0, seconds/3)
    return ("[0:a]aformat=sample_rates=48000:channel_layouts=mono,asplit=2[voice][key];"
            "[1:a]aformat=sample_rates=48000:channel_layouts=mono,volume=0.16,"
            f"atrim=duration={seconds:.3f},afade=t=in:d={fade:.3f},afade=t=out:st={seconds-fade:.3f}:d={fade:.3f}[bed];"
            "[bed][key]sidechaincompress=threshold=0.025:ratio=6:attack=20:release=350[duck];"
            f"[voice][duck]amix=inputs=2:duration=first:normalize=0,{MASTER_FILTER}[out]")
