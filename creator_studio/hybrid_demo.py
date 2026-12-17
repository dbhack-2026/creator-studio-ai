"""Bounded local animated explainer pilot (Kokoro only by default)."""
import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch
from .engine import render
from .limits import cloud_mode, compact_mode
from .quality import inspect_audio

ROWS=[
    ("Could glasses replace your phone?", "Imagine leaving your phone in your pocket, while your glasses show useful information.", "interaction","phone","glasses"),
    ("Navigation", "Directions could appear as you walk, instead of looking down at a screen.", "spatial","person","map"),
    ("A new interface", "Glasses could show a small map only when a turn is coming.", "interaction","glasses","map"),
    ("Power budget", "A small battery must provide power to the chip without adding too much weight.", "cause_effect","battery","chip"),
    ("Hands-free capture", "A camera in the frame could capture moments without holding up a phone.", "interaction","camera","glasses"),
    ("Privacy", "A visible recording indicator and clear controls would help protect the people nearby.", "cause_effect","camera","shield"),
    ("What changes", "The phone may remain useful while glasses handle a few carefully chosen tasks.", "interaction","glasses","phone"),
]
# Explicit editorial choices per authored beat; no inference from keywords.
ACTIONS={2:"inspect",4:"present",6:"compare"}
MECHANISMS={3:"power",5:"recording"}

def build_spec(tts="kokoro"):
    return {"title":"Could glasses replace your phone?","format":"vertical","tts":tts,"voice":"af_heart","stock":False,
            "scenes":[{"heading":h,"narration":n,"explainer":{"intent":i,"subject":s,"target":t,**({"action":ACTIONS[k]} if k in ACTIONS else {}),**({"mechanism":MECHANISMS[k]} if k in MECHANISMS else {})}} for k,(h,n,i,s,t) in enumerate(ROWS)]}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    if cloud_mode() or compact_mode() or args.output.exists():
        p.error("Use a new directory in local CPU mode")
    from .original_score import generate
    with tempfile.TemporaryDirectory(prefix="creator-hybrid-score-") as tmp:
        generate(Path(tmp))
        with patch.dict(os.environ,{"CREATOR_HYBRID_EXPLAINER":"1","CREATOR_SEMANTIC_MODEL":"","CREATOR_LOCAL_MUSIC":tmp}):
            report=render(build_spec(),args.output,1080)
    video=args.output/"final.mp4"
    audio=inspect_audio(video)
    print(json.dumps({"quality":report["quality"],"hybrid":report["hybrid_review"],"audio":audio,
                      "caption_measured_scenes":report["caption_measured_scenes"],"background_music":report["background_music"],
                      "narration":report["narration_engine"],"duplicate_review":report.get("duplicate_review")},indent=2))
    subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(video),"-f","null","-"],check=True,timeout=120)
    if not 30<=report["duration"]<=60 or not audio["passes"] or report["caption_measured_scenes"]!=len(ROWS):
        raise RuntimeError("Hybrid technical preview gate failed")
    # This tests rendering, not factual relevance or publication readiness.
if __name__=="__main__":
    main()
