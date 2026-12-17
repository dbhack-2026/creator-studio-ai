"""Bounded local animated explainer pilot (Kokoro only by default)."""
import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path
from contextlib import nullcontext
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
ACTIONS={2:"fit",4:"present",6:"compare"}
MECHANISMS={3:"power",5:"recording"}
ENVIRONMENTS={1:"street"}
COVERAGE={2:"detail_cut"}

STUDIO_SUBJECTS={0:"smart glasses",4:"camera lens"}
# The navigation beat contrasts looking down at a phone with future eyewear.
# A close-up of the real current behavior is a truthful cutaway; a generic
# street view or VR headset does not demonstrate it.
# Close instead on a distinct, authentic example of a useful phone task.
# Keep the hypothetical glasses interface as an authored illustration: generic
# VR headset footage is not evidence of the proposed glasses capability.
FOOTAGE_SUBJECTS={1:"person looking down at a smartphone",6:"hands using a smartphone"}

def build_spec(tts="kokoro", mixed_studio=False, cleared_footage=False):
    result={"title":"Could glasses replace your phone?","format":"vertical","tts":tts,"voice":"af_heart","stock":False,
            "scenes":[{"heading":h,"narration":n,"explainer":{"intent":i,"subject":s,"target":t,**({"action":ACTIONS[k]} if k in ACTIONS else {}),**({"mechanism":MECHANISMS[k]} if k in MECHANISMS else {}),**({"environment":ENVIRONMENTS[k]} if k in ENVIRONMENTS else {}),**({"coverage":COVERAGE[k]} if k in COVERAGE else {})}} for k,(h,n,i,s,t) in enumerate(ROWS)]}
    if mixed_studio:
        for k,subject in STUDIO_SUBJECTS.items():
            scene=result["scenes"][k]
            scene.update(query=subject,studio_alternative=True)
    if cleared_footage:
        result["stock"]=True
        for k,subject in FOOTAGE_SUBJECTS.items():
            result["scenes"][k].update(query=subject,footage_alternative=True)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("--mixed-studio",action="store_true",help="Mix selected original Blender clips into the pilot")
    p.add_argument("--cleared-footage",action="store_true",help="Try shot-bound locally acquired footage; requires local verifier and reviewed handoff")
    args=p.parse_args()
    if cloud_mode() or compact_mode() or args.output.exists():
        p.error("Use a new directory in local CPU mode")
    from .original_score import generate
    from .local_originals import prepare_originals
    if args.cleared_footage and not (os.getenv("CREATOR_SEMANTIC_MODEL") and os.getenv("CREATOR_WEB_HANDOFF")):
        p.error("Cleared footage requires CREATOR_SEMANTIC_MODEL and CREATOR_WEB_HANDOFF")
    spec=build_spec(mixed_studio=args.mixed_studio,cleared_footage=args.cleared_footage)
    with tempfile.TemporaryDirectory(prefix="creator-hybrid-") as tmp:
        root=Path(tmp)
        score=root/"score"
        score.mkdir()
        generate(score)
        with patch.dict(os.environ,{"CREATOR_HYBRID_EXPLAINER":"1","CREATOR_SEMANTIC_MODEL":os.getenv("CREATOR_SEMANTIC_MODEL","") if args.cleared_footage else "","CREATOR_LOCAL_MUSIC":str(score)}):
            rows=[(s["heading"],s["narration"],s.get("query","")) for s in spec["scenes"]]
            settings={"CREATOR_STUDIO_ANIMATE":"1","CREATOR_SUBJECT_MOTION":"1",
                      "CREATOR_STUDIO_EXTENDED_MOTION":"1","CREATOR_STUDIO_ADAPTIVE_DURATION":"1",
                      "CREATOR_ANIMATION_PROFILE":"draft"} if args.mixed_studio else {}
            with patch.dict(os.environ,settings):
                with prepare_originals(root,rows) if args.mixed_studio else nullcontext():
                    report=render(spec,args.output,1080)
    video=args.output/"final.mp4"
    audio=inspect_audio(video)
    print(json.dumps({"quality":report["quality"],"hybrid":report["hybrid_review"],"audio":audio,
                      "caption_measured_scenes":report["caption_measured_scenes"],"background_music":report["background_music"],
                      "narration":report["narration_engine"],"duplicate_review":report.get("duplicate_review")},indent=2))
    subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(video),"-f","null","-"],check=True,timeout=120)
    if not 30<=report["duration"]<=60 or not audio["passes"] or report["caption_measured_scenes"]!=len(ROWS):
        raise RuntimeError("Hybrid technical preview gate failed")
    if args.mixed_studio and len(report["hybrid_review"]["alternative_decisions"])!=len(STUDIO_SUBJECTS):
        raise RuntimeError("Mixed pilot failed authored shot comparison")
    # This tests rendering, not factual relevance or publication readiness.
if __name__=="__main__":
    main()
