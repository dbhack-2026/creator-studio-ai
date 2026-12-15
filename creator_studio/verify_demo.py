"""Verify local demo receipt integrity; not a signature or editorial approval."""
import argparse
import hashlib
import json
from pathlib import Path

def verify(root: Path):
    receipt = json.loads((root / "acceptance.json").read_text(encoding="utf-8"))
    if receipt.get("file") not in ("final.mp4", "finished.mp4"):
        raise ValueError("Invalid candidate filename")
    if receipt.get("technical_acceptance") is not True or receipt.get("narration") != "kokoro":
        raise ValueError("Missing neural acceptance")
    candidate = root / receipt["file"]
    if candidate.is_symlink() or not candidate.is_file():
        raise ValueError("Missing regular candidate")
    if candidate.stat().st_size != receipt["bytes"] or receipt["bytes"] <= 0:
        raise ValueError("Candidate size mismatch")
    digest = hashlib.sha256()
    with candidate.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != receipt["sha256"]:
        raise ValueError("Candidate checksum mismatch")
    return candidate

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print("Integrity verified:", verify(args.output))
    print("Editorial review still required; receipt is not authenticated.")

if __name__ == "__main__":
    main()
