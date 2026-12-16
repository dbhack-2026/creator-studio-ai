"""Actual encoded same-pixel repeat vs distinct visual controls across topics."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image

from creator_studio.duplicate_review import fingerprints, assess_duplicates
from creator_studio.engine import render
from creator_studio.editorial import review_shots
from creator_studio.frame_motion import review_export_motion
from test_frame_motion import render_fixture
from test_web_handoff import tone


class ExportDuplicateTests(unittest.TestCase):
    def test_blank_and_missing_are_not_certification(self):
        frames=[Image.new("L",(96,96),12)]*8
        self.assertEqual(fingerprints(frames),[])
        report=assess_duplicates({0:[]},1)
        self.assertEqual(report["status"],"insufficient_evidence")
        self.assertIsNone(report["repeat_candidate_count"])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_actual_render_hidden_repeat_cross_topic(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for i,subject in enumerate(("battery technology","volcanic eruption","mountain railway")):
                with self.subTest(subject=subject):
                    work=root/str(i);work.mkdir()
                    original=work/"first.mp4";different=work/"second.mp4";repeat=work/"third.mp4"
                    render_fixture(original,i,"subject")
                    render_fixture(different,(i+1)%3,"subject")
                    shutil.copyfile(original,repeat)
                    # Unique metadata deliberately hides the repeated pixels.
                    tags=[subject+" opening",subject+" detail",subject+" conclusion"]
                    manifest=[{"file":name,"source":f"original:{i}-{j}","tags":tag,"photographer":"fixture",
                               "license":"original","visual_type":"studio_3d","composition_id":f"composition-{j}",
                               "duration":4} for j,(name,tag) in enumerate(zip(("first.mp4","second.mp4","third.mp4"),tags))]
                    (work/"manifest.json").write_text(json.dumps(manifest))
                    spec={"title":subject,"format":"landscape","stock":True,"scenes":[
                        {"query":tag,"heading":tag,"narration":f"{tag} describes a different point."} for tag in tags]}
                    env={"CREATOR_CLOUD":"0","CREATOR_COMMONS":"0","CREATOR_ARCHIVE":"0","CREATOR_OPENVERSE":"0",
                         "CREATOR_LOCAL_MEDIA":"","CREATOR_STUDIO_MEDIA":str(work),"CREATOR_SEMANTIC_MODEL":"",
                         "CREATOR_WEB_HANDOFF":"","CREATOR_MOTION_SELECTION":"0","CREATOR_PREFER_STUDIO_MOTION":"0",
                         "CREATOR_CONTINUOUS_ORIGINAL_MOTION":"0","CREATOR_EXPORT_DUPLICATE_REVIEW":"1"}
                    with patch.dict(os.environ,env),patch("creator_studio.engine.speak",tone),patch("creator_studio.engine.search_stock",return_value=[]),patch("creator_studio.engine.pexels.discover",return_value=[]):
                        r=render(spec,work/"out",360)
                    path=work/"out"/"final.mp4"
                    subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(path),"-f","null","-"],check=True,timeout=30)
                    before=review_shots(r["visual_sources"])
                    self.assertFalse(any("repeat" in f["code"] for f in before["findings"]))
                    after=r["duplicate_review"]
                    print(subject,"metadata repeat 0 vs pixel candidates",after,flush=True)
                    self.assertEqual(after["status"],"sampled")
                    self.assertEqual([p["scene_indices"] for p in after["pairs"]],[[0,2]])
                    self.assertIn("exported_visual_repeat_review_required",r["presentation_review"]["blockers"])
                    self.assertFalse(after["identity_verified"])
                    legacy=review_export_motion(path,r["visual_sources"],r["duration"])
                    self.assertEqual(legacy["candidate_seconds"],r["frame_motion_review"]["candidate_seconds"])
                    # Distinct first/second shots are an actual negative (no false pair).
                    self.assertNotIn([0,1],[p["scene_indices"] for p in after["pairs"]])
