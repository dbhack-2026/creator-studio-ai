"""Isolated renderer process for cloud jobs."""
import json
import sys
from .engine import ROOT, render
from .limits import bounded_int, storage_check

def main():
    job_id=sys.argv[1]
    if len(job_id)!=32 or any(c not in "0123456789abcdef" for c in job_id):
        raise ValueError("Invalid job ID")
    folder=ROOT/job_id
    storage_check(ROOT)
    resolution=bounded_int("CREATOR_RESOLUTION",720,360,1080)
    if resolution not in (360,720,1080):
        raise ValueError("Resolution must be 360, 720 or 1080")
    render(json.loads((folder/"spec.json").read_text()),folder,resolution)

if __name__=="__main__":
    main()
