"""Actual exported same-script controls for the local hybrid mode."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from creator_studio.engine import render,validate
from creator_studio.hybrid import validate_explainer,style_for,draw_frame
from test_web_handoff import tone

TOPICS=[
    ("Battery technology",[("A battery stores energy.","interaction","battery","bulb"),
     ("A person carries power to the station.","spatial","person","station"),
     ("A battery supplies energy to a bulb.","cause_effect","battery","bulb")]),
    ("Volcanic science",[("Observe the volcano from a distance.","interaction","volcano","lava"),
     ("A volcano releases hot lava.","spatial","volcano","lava"),
     ("Molten lava escapes the volcano.","cause_effect","volcano","lava")]),
    ("Railway travel",[("Passengers inspect a map before departure.","interaction","map","train"),
     ("The train carries passengers to a station.","spatial","train","station"),
     ("A train connects people to a station.","cause_effect","train","station")])
]

class HybridTests(unittest.TestCase):
    def test_validate_and_cloud_fail_closed(self):
        good={"intent":"spatial","subject":"train","target":"station"}
        self.assertEqual(style_for(validate_explainer(good)),"miniature")
        for bad in ({**good,"extra":"x"},{**good,"subject":"https://evil.test"},{**good,"target":"lava"},
                    {**good,"intent":[]},{**good,"target":"train"}):
            with self.assertRaises(ValueError):validate_explainer(bad)
        spec={"title":"test","scenes":[{"narration":"The train goes to the station.","explainer":good}]}
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ,{"CREATOR_CLOUD":"1","CREATOR_HYBRID_EXPLAINER":"1","CREATOR_COMPACT":"0"}):
                with self.assertRaises(ValueError):render(spec,Path(tmp)/"blocked",360)
                self.assertFalse((Path(tmp)/"blocked").exists())
            with patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_HYBRID_EXPLAINER":"1","CREATOR_COMPACT":"0"}):
                with self.assertRaises(ValueError):render({**spec,"format":"landscape"},Path(tmp)/"blocked",360)
                self.assertFalse((Path(tmp)/"blocked").exists())
            with patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_HYBRID_EXPLAINER":"0"}):
                with self.assertRaises(ValueError):render(spec,Path(tmp)/"blocked",360)
        with self.assertRaises(ValueError):
            validate({"title":"test","scenes":[{"narration":"test","graphic":{},"explainer":good}]})

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_actual_cross_topic_same_script_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            for i,(topic,rows) in enumerate(TOPICS):
                with self.subTest(topic=topic):
                    work=Path(tmp)/str(i);work.mkdir()
                    common=[{"heading":topic,"query":topic,"narration":n} for n,*_ in rows]
                    plans=[{"intent":intent,"subject":subject,"target":target} for _,intent,subject,target in rows]
                    env={"CREATOR_CLOUD":"0","CREATOR_HYBRID_EXPLAINER":"1","CREATOR_SEMANTIC_MODEL":"",
                         "CREATOR_LOCAL_MUSIC":"","CREATOR_EXPORT_DUPLICATE_REVIEW":"1","CREATOR_WEB_HANDOFF":""}
                    with patch.dict(os.environ,env),patch("creator_studio.engine.speak",tone):
                        before=render({"title":topic,"stock":False,"scenes":common},work/"before",360)
                        after=render({"title":topic,"stock":False,"scenes":[{**s,"explainer":p} for s,p in zip(common,plans)]},work/"after",360)
                    self.assertAlmostEqual(before["duration"],after["duration"],delta=.1)
                    self.assertEqual([s["kind"] for s in before["visual_sources"]],["editorial_illustration"]*3)
                    self.assertEqual([s["explainer_style"] for s in after["visual_sources"]],["character","miniature","metaphor"])
                    self.assertEqual(after["hybrid_review"]["native_generated_frames"],270)
                    self.assertEqual(after["frame_motion_review"]["candidate_seconds"],0)
                    self.assertFalse(after["hybrid_review"]["semantic_verified"])
                    self.assertIn("hybrid_direction_unverified",after["quality_review"]["blockers"])
                    for label in ("before","after"):
                        subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(work/label/"final.mp4"),"-f","null","-"],check=True,timeout=30)
                    b=sum(s["candidate_seconds"] for s in before["frame_motion_review"]["shots"])
                    a=after["hybrid_review"]["explainer_candidate_seconds"]
                    print(topic,"raw localized motion before",b,"explainer proxy after",a, "duration",after["duration"],flush=True)
                    # A declared style alone must never establish motion; actual decoded pixels required.
                    self.assertGreater(a,0.)
