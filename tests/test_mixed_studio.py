"""End-to-end hybrid original-motion routing controls (synthetic fixtures)."""
import hashlib
import json
import os
import random
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw
from creator_studio.engine import render, validate, select_studio_motion

TOPICS=(
    ("battery technology","battery","bulb"),
    ("volcanic eruption","volcano","lava"),
    ("mountain railway","train","station"),
)

def tone(text,path,engine,voice):
    subprocess.run(["ffmpeg","-y","-v","error","-f","lavfi","-i",
                    "sine=frequency=440:duration=4.5","-ar","24000",str(path)],check=True)
    return []

def source_clip(root,topic,idx):
    # Synthetic motion-only fixture: never evidence of real 3D or relevance.
    bg=Image.new("RGB",(360,640),"#263846")
    draw=ImageDraw.Draw(bg)
    rng=random.Random(73+idx)
    for j in range(240):
        x,y=rng.randrange(360),rng.randrange(640)
        v=rng.randrange(40,180)
        draw.rectangle((x,y,x+rng.randrange(12,35),y+rng.randrange(12,35)),fill=(v,v,v))
    for i in range(60):
        im=bg.copy()
        d=ImageDraw.Draw(im)
        x=34+round(230*i/59)
        if idx==0:
            d.rounded_rectangle((x,245,x+85,400),radius=12,fill="#f3cb72")
        elif idx==1:
            d.polygon([(x,388),(x+45,235),(x+90,388)],fill="#eeb4a2")
        else:
            d.rectangle((x,267,x+92,380),fill="#f0eada")
        im.save(root/f"frame-{i:03}.png")
    clip=root/"clip.mp4"
    subprocess.run(["ffmpeg","-y","-v","error","-framerate","15","-i",str(root/"frame-%03d.png"),
                    "-c:v","libx264","-threads","2","-pix_fmt","yuv420p",str(clip)],check=True)
    item={"file":clip.name,"tags":topic,"source":"original:fixture-"+str(idx),
          "photographer":"Synthetic test fixture","license":"original","visual_type":"studio_3d"}
    (root/"manifest.json").write_text(json.dumps([item]))
    return clip,item

class MixedStudioTests(unittest.TestCase):
    def test_studio_direction_guard(self):
        base={"title":"test","scenes":[{"narration":"Test","query":"battery","studio_motion":True}]}
        self.assertTrue(validate(base)["scenes"][0]["studio_motion"])
        for extra in ({"studio_motion":False},{"query":""},{"explainer":{"intent":"interaction","subject":"battery","target":"bulb"}}):
            with self.assertRaises(ValueError):
                validate({**base,"scenes":[{**base["scenes"][0],**extra}]})
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"CREATOR_CLOUD":"1","CREATOR_HYBRID_EXPLAINER":"1"}):
            with self.assertRaises(ValueError):
                render(base,Path(tmp)/"blocked",360)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_mixed_same_script_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for idx,(topic,subject,target) in enumerate(TOPICS):
                with self.subTest(topic=topic):
                    media=root/f"media-{idx}";media.mkdir()
                    clip,item=source_clip(media,topic,idx)
                    before={"title":topic,"stock":False,"scenes":[
                        {"narration":f"The subject is {topic}.","heading":topic,"explainer":{"intent":"interaction","subject":subject,"target":target}},
                        {"narration":f"Here is another view of {topic}.","heading":topic,"explainer":{"intent":"cause_effect","subject":subject,"target":target}}]}
                    after={**before,"scenes":[before["scenes"][0],{"narration":before["scenes"][1]["narration"],
                            "heading":topic,"query":topic,"studio_motion":True}]}
                    env={"CREATOR_CLOUD":"0","CREATOR_COMPACT":"0","CREATOR_HYBRID_EXPLAINER":"1",
                         "CREATOR_STUDIO_MEDIA":str(media),"CREATOR_LOCAL_MUSIC":"","CREATOR_SEMANTIC_MODEL":"",
                         "CREATOR_WEB_HANDOFF":"","CREATOR_CONTINUOUS_ORIGINAL_MOTION":"0"}
                    with patch.dict(os.environ,env),patch("creator_studio.engine.speak",tone),patch("creator_studio.engine.search_stock",side_effect=AssertionError("network discovery prohibited")):
                        a=render(before,root/f"before-{idx}",360)
                        b=render(after,root/f"after-{idx}",360)
                    self.assertAlmostEqual(a["duration"],b["duration"],delta=.1)
                    self.assertEqual(a["hybrid_review"]["studio_shots"],0)
                    self.assertEqual(b["hybrid_review"]["studio_shots"],1)
                    shot=b["visual_sources"][1]
                    self.assertEqual(shot["kind"],"original_3d")
                    self.assertEqual(shot["asset_sha256"],hashlib.sha256(clip.read_bytes()).hexdigest())
                    self.assertFalse(shot["playback_plan"]["loops"])
                    self.assertFalse(b["hybrid_review"]["semantic_verified"])
                    self.assertIn("hybrid_direction_unverified",b["quality_review"]["blockers"])
                    self.assertGreater(b["hybrid_review"]["studio_candidate_seconds"],0)
                    self.assertEqual(b["credits"][0]["source"],item["source"])
                    for label in ("before","after"):
                        subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(root/f"{label}-{idx}"/"final.mp4"),"-f","null","-"],check=True,timeout=30)
                    print(topic, a["hybrid_review"]["explainer_candidate_seconds"],"->",b["hybrid_review"]["explainer_candidate_seconds"],"+",b["hybrid_review"]["studio_candidate_seconds"],"of",b["duration"],flush=True)
                    for query,used in ((topic+" unrelated",set()),(topic,{item["source"]})):
                        with self.assertRaises(ValueError):
                            select_studio_motion(str(media),query,used,root/"rejected.mp4",(360,640))
                    for invalid in ({**item,"license":"CC-BY-4.0"},{**item,"provider":"commons"},{**item,"source":"https://example.invalid/clip"}):
                        (media/"manifest.json").write_text(json.dumps([invalid]))
                        with self.assertRaises(ValueError):
                            select_studio_motion(str(media),topic,set(),root/"rejected.mp4",(360,640))
                    # Valid metadata must not turn a static clip into a motion source.
                    static=media/"static.mp4"
                    subprocess.run(["ffmpeg","-y","-v","error","-loop","1","-i",str(media/"frame-000.png"),"-t","2","-c:v","libx264","-threads","2","-pix_fmt","yuv420p",str(static)],check=True)
                    (media/"manifest.json").write_text(json.dumps([{**item,"file":static.name}]))
                    with self.assertRaises(ValueError):
                        select_studio_motion(str(media),topic,set(),root/"rejected.mp4",(360,640))
