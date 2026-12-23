"""Decoded camera direction on real clip assembly, with synthetic photo fixtures."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

from creator_studio.clips import assemble_preview, render_clip
from creator_studio.engine import run
from creator_studio.quality import scene_filter
from creator_studio.still_direction import requested_camera


def voice(text, path, *args, **kwargs):
    run(["ffmpeg","-v","error","-y","-f","lavfi","-i",
         "sine=frequency=600:duration=2.2","-ar","24000",str(path)])


def red_width(video, seconds):
    # Decode the center of the frame, away from burned captions.
    raw = subprocess.run(["ffmpeg","-v","error","-ss",str(seconds),"-i",str(video),
                          "-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","-"],
                         check=True,capture_output=True,timeout=15).stdout
    image = Image.frombytes("RGB",(640,360),raw)
    return sum(r>180 and g<70 and b<70 for r,g,b in (image.getpixel((x,160)) for x in range(640)))


def plan(topic):
    rows = [
        ("detail", f"A close-up shows {topic} details.", "close-up"),
        ("wide", f"A wide view shows {topic} context.", "wide view"),
        ("reject", f"A close-up shows {topic} edges.", "close-up"),
        ("annotated", f"First inspect {topic}, then compare the detail.", "context"),
    ]
    scenes=[]
    for ident,narration,setting in rows:
        process = ident == "annotated"
        labels = [f"inspect {topic}","compare the detail"] if process else [topic, narration.split(topic)[-1].strip().rstrip(".")]
        scenes.append({"scene_id":ident,"subject":topic,"action":"inspect",
                       "setting":setting,"narration":narration,"media_strategy":"adaptive",
                       "visual_goal":"explain_process" if process else "show_action",
                       "graphic":{"layout":"sequence","labels":labels}})
    return {"schema_version":1,"title":topic,"stock":True,"format":"landscape","scenes":scenes}


class StillDirectionTests(unittest.TestCase):
    def test_intent_and_legacy_filter(self):
        self.assertEqual(requested_camera({"narration":"A close-up of a leaf."},3,False)[0],"push")
        self.assertEqual(requested_camera({"narration":"A wider view of a leaf."},3,False)[0],"pull")
        self.assertEqual(requested_camera({"narration":"Not a close-up."},3,False)[0],"fixed")
        self.assertEqual(requested_camera({"narration":"A close-up and wide view."},3,False)[0],"fixed")
        self.assertEqual(requested_camera({},1.5,False)[0],"fixed")
        self.assertEqual(requested_camera({},3,True)[0],"fixed")
        self.assertIn("1.02+0.06",scene_filter(640,360,True))
        self.assertNotIn("zoompan",scene_filter(640,360,True,still_camera="fixed"))
        with self.assertRaises(ValueError):
            scene_filter(640,360,True,still_camera="pan")

    def test_rendered_direction_and_crop_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            assets = root/"assets"
            assets.mkdir()
            # A precise synthetic marker for optical scale measurements.
            photo=Image.new("RGB",(640,360),(25,55,90))
            ImageDraw.Draw(photo).rectangle((120,100,519,220),fill=(245,12,12))
            photo.save(assets/"fixture.png")
            env={"CREATOR_CLOUD":"0","CREATOR_LOCAL_MEDIA":str(assets),"CREATOR_STUDIO_MEDIA":"",
                 "CREATOR_COMMONS":"0","CREATOR_ARCHIVE":"0","CREATOR_OPENVERSE":"0",
                 "CREATOR_SEMANTIC_MODEL":"fixture","CREATOR_LOCAL_MUSIC":"","CREATOR_MOTION_SELECTION":"0",
                 "CREATOR_WEB_HANDOFF":"","CREATOR_SCHEMATIC_3D":"0"}
            with patch.dict(os.environ,env),patch("creator_studio.engine.speak",voice), \
                 patch("creator_studio.engine.SemanticVerifier") as model, \
                 patch("creator_studio.engine.search_stock",return_value=[]), \
                 patch("creator_studio.engine.pexels.discover",return_value=[]):
                # Reject only the tight crop on the edges narration. The
                # base-aspect image still passes the existing gate.
                model.return_value.score.side_effect=lambda image,text: .1 if image.width<620 and "edges" in text else .5
                for topic in ("glacier","engine"):
                    with self.subTest(topic=topic):
                        (assets/"manifest.json").write_text(json.dumps([{
                            "file":"fixture.png","source":f"fixture:{topic}","photographer":"synthetic test fixture",
                            "license":"CC0","tags":f"{topic} inspect close-up wide view context"}]))
                        spec=plan(topic)
                        work=root/topic
                        versions={}
                        for scene in spec["scenes"]:
                            ident=scene["scene_id"]
                            record=render_clip(spec,work,ident)
                            versions[ident]=record["version"]
                            src=record["visual_source"]
                            self.assertEqual(src["kind"],"licensed_photo")
                            self.assertTrue(src["semantic_evidence"]["accepted"])
                            self.assertFalse(src["subject_motion_verified"])
                            direction=src["still_camera"]
                            expected={"detail":"push","wide":"pull","reject":"fixed","annotated":"fixed"}[ident]
                            self.assertEqual(direction["mode"],expected)
                            if ident=="reject":
                                self.assertEqual(direction["reason"],"tight_crop_not_accepted")
                                self.assertFalse(direction["tight_crop_evidence"]["accepted"])
                            if ident=="annotated":
                                self.assertEqual(direction["reason"],"annotation_stability")
                                self.assertEqual(src["annotation_status"],"rendered")
                            path=work/"clips"/ident/record["version"]/"final.mp4"
                            a,b=red_width(path,.15),red_width(path,1.95)
                            print(topic,ident,"decoded marker width",a,"->",b,flush=True)
                            if expected=="push":
                                self.assertGreater(b-a,15)
                            elif expected=="pull":
                                self.assertGreater(a-b,15)
                            else:
                                self.assertLessEqual(abs(b-a),2)
                        out=assemble_preview(spec,work,versions)
                        self.assertEqual(out["review_status"],"draft_not_approved")
                        self.assertFalse(out["editorially_verified"])
                        self.assertEqual(out["caption_audit"]["status"],"measured")
                        run(["ffmpeg","-v","error","-xerror","-i",
                             str(work/"previews"/out["export_id"]/out["video"]),"-f","null","-"])
