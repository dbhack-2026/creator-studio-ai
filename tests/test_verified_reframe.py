"""Actual encoded portrait exports: verify and render the same fixed composition."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from PIL import ImageStat
from creator_studio.engine import render
from creator_studio.motion_selection import MotionSelectionBudget,select_verified_reframe
from test_frame_motion import render_fixture
from test_web_handoff import entry,write_manifest,tone


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
class VerifiedReframeTests(unittest.TestCase):
    def test_cross_topic_actual_off_center_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for i,(query,anchor) in enumerate((("battery technology",0.),("volcanic eruption",1.),("mountain railway",0.))):
                with self.subTest(query=query):
                    work=root/str(i);work.mkdir()
                    raw=work/"raw.mp4";source=work/"wide.mp4"
                    render_fixture(raw,i,"subject")
                    subprocess.run(["ffmpeg","-v","error","-y","-i",str(raw),"-vf",
                                    f"scale=300:540,pad=960:540:{0 if anchor==0 else 660}:0:black",
                                    "-c:v","libx264","-threads","1",str(source)],check=True)
                    narration=query+" in motion."
                    manifest=write_manifest(work,[entry(source,query,narration,i+1)])
                    spec={"title":query,"format":"vertical","stock":True,
                          "scenes":[{"query":query,"heading":query,"narration":narration}]}
                    env={"CREATOR_CLOUD":"0","CREATOR_COMMONS":"0","CREATOR_ARCHIVE":"0","CREATOR_OPENVERSE":"0",
                         "CREATOR_LOCAL_MEDIA":"","CREATOR_STUDIO_MEDIA":"","CREATOR_SEMANTIC_MODEL":"fixture",
                         "CREATOR_WEB_HANDOFF":str(manifest),"CREATOR_MOTION_SELECTION":"1",
                         "CREATOR_INTERVAL_SELECTION":"1","CREATOR_PREFER_STUDIO_MOTION":"0"}
                    def run_case(label,enabled,reject_context=False):
                        def score(image,text):
                            # Deterministic pixel-based relevance control; not a real CLIP model.
                            if reject_context and text==narration:
                                return .1
                            return .5 if ImageStat.Stat(image.convert("L")).mean[0]>20 else .1
                        with patch.dict(os.environ,{**env,"CREATOR_REFRAME_SELECTION":enabled}), \
                             patch("creator_studio.engine.speak",tone),patch("creator_studio.engine.SemanticVerifier") as verifier, \
                             patch("creator_studio.engine.search_stock",return_value=[]),patch("creator_studio.engine.pexels.discover",return_value=[]):
                            verifier.return_value.score.side_effect=score
                            return render(spec,work/label,360)
                    before=run_case("before","0")
                    after=run_case("after","1")
                    negative=run_case("reject-context","1",True)
                    shot=after["visual_sources"][0]
                    self.assertEqual(before["visual_sources"][0]["kind"],"editorial_illustration")
                    self.assertEqual(shot["kind"],"stock_footage")
                    self.assertEqual(shot["source_crop_anchor"],anchor)
                    self.assertTrue(shot["semantic_evidence"]["accepted"])
                    self.assertEqual(shot["source_interval_attempts"][0]["crop_anchor"],.5)
                    self.assertLessEqual(len(shot["source_interval_attempts"]),3)
                    self.assertEqual(negative["visual_sources"][0]["kind"],"editorial_illustration")
                    self.assertEqual(negative["credits"],[])
                    self.assertEqual(len(after["credits"]),1)
                    self.assertAlmostEqual(after["duration"],before["duration"],delta=.1)
                    self.assertGreaterEqual(after["frame_motion_review"]["candidate_seconds"],1.5)
                    self.assertEqual(before["frame_motion_review"]["candidate_seconds"],0.)
                    print(query,"anchor",anchor,"decoded motion seconds",before["frame_motion_review"]["candidate_seconds"],"->",
                          after["frame_motion_review"]["candidate_seconds"],flush=True)
                    # Independently check the exported *pixels* contain the side subject,
                    # not simply a semantic or motion report.
                    raw_frame=subprocess.run(["ffmpeg","-v","error","-ss","1","-i",str(work/"after"/"final.mp4"),
                                              "-frames:v","1","-vf","crop=iw:ih/2:0:0,scale=64:64,format=gray",
                                              "-f","rawvideo","pipe:1"],check=True,capture_output=True).stdout
                    self.assertEqual(len(raw_frame),4096)
                    self.assertGreater(sum(raw_frame)/len(raw_frame),20)

    def test_same_budget_and_context_failure_does_not_trigger_crop(self):
        subject_failed={"accepted":False,"frames":[{"method":"clip_cosine","accepted":False,"score":.1,"threshold":.24}]*3}
        context_failed={"accepted":False,"frames":[{"method":"clip_subject_and_narration","accepted":False,"score":.3}]*3}
        budget=MotionSelectionBudget(True);calls=[]
        for _ in range(3):
            best,attempts=select_verified_reframe("unused",8,3,(360,640),budget,
                lambda t,a: calls.append((t,a)) or subject_failed)
            self.assertIsNone(best)
        self.assertEqual(len(calls),7) # three base checks plus four shared alternates
        self.assertEqual(budget.remaining_extra_intervals,0)
        budget=MotionSelectionBudget(True);calls=[]
        best,attempts=select_verified_reframe("unused",8,3,(360,640),budget,
            lambda t,a: calls.append((t,a)) or context_failed)
        self.assertIsNone(best)
        self.assertTrue(all(a==.5 for t,a in calls))

if __name__=="__main__":
    unittest.main()
