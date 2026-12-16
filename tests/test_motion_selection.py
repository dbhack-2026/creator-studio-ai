"""Real local rendered before/after controls for motion-aware shot choice."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from creator_studio.engine import render, iter_stock_candidates
from creator_studio.motion_selection import MotionSelectionBudget
from test_frame_motion import render_fixture


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class MotionSelectionTests(unittest.TestCase):
    def test_select_moving_alternative_without_relaxing_provenance(self):
        def voice(text,path,*args,**kwargs):
            subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","sine=frequency=220:duration=3","-ar","24000",str(path)],check=True)
            return []
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for i,topic in enumerate(("battery","volcano","train")):
                with self.subTest(topic=topic):
                    media=root/topic
                    media.mkdir()
                    render_fixture(media/"static.mp4",i,"static")
                    render_fixture(media/"subject.mp4",i,"subject")
                    items=[{"file":name+".mp4","source":f"fixture:{topic}:{name}","photographer":"test fixture",
                            "license":"original","visual_type":"studio_3d","tags":topic,"duration":4} for name in ("static","subject")]
                    (media/"manifest.json").write_text(json.dumps(items))
                    spec={"title":topic,"format":"landscape","stock":True,"scenes":[{"heading":topic,"narration":"A controlled sample of subject motion.","query":topic}]}
                    results=[]
                    env={"CREATOR_CLOUD":"0","CREATOR_STUDIO_MEDIA":str(media),"CREATOR_LOCAL_MEDIA":"",
                         "CREATOR_COMMONS":"0","CREATOR_OPENVERSE":"0","CREATOR_ARCHIVE":"0","CREATOR_SEMANTIC_MODEL":""}
                    for enabled in ("0","1"):
                        with patch.dict(os.environ,{**env,"CREATOR_MOTION_SELECTION":enabled}),patch("creator_studio.engine.speak",voice),patch("creator_studio.engine.search_stock",return_value=[]),patch("creator_studio.engine.pexels.discover",return_value=[]):
                            results.append(render(spec,root/f"{topic}-{enabled}",360))
                    before,after=results
                    self.assertEqual(before["visual_sources"][0]["asset_source"],f"fixture:{topic}:static")
                    shot=after["visual_sources"][0]
                    print(topic,"before",before["frame_motion_review"]["candidate_screen_fraction"],"after",after["frame_motion_review"]["candidate_screen_fraction"],shot.get("motion_selection"),flush=True)
                    self.assertEqual(shot["asset_source"],f"fixture:{topic}:subject")
                    self.assertEqual(shot["asset_license"],"original")
                    self.assertEqual(shot["motion_selection"]["alternatives_attempted"],1)
                    self.assertEqual(len(after["credits"]),1)
                    self.assertGreater(after["frame_motion_review"]["candidate_screen_fraction"],before["frame_motion_review"]["candidate_screen_fraction"]+.3)
                    self.assertFalse((root/f"{topic}-1"/"motion-fallback-01.mp4").exists())
                    # No alternate motion asset: the accepted static fallback is preserved.
                    if i==0:
                        (media/"manifest.json").write_text(json.dumps(items[:1]))
                        with patch.dict(os.environ,{**env,"CREATOR_MOTION_SELECTION":"1"}),patch("creator_studio.engine.speak",voice),patch("creator_studio.engine.search_stock",return_value=[]),patch("creator_studio.engine.pexels.discover",return_value=[]):
                            fallback=render(spec,root/"fallback",360)
                        self.assertEqual(fallback["visual_sources"][0]["asset_source"],f"fixture:{topic}:static")
                        self.assertFalse((root/"fallback"/"motion-fallback-01.mp4").exists())

    def test_no_extra_provider_search_after_accepted_fallback(self):
        calls=[]
        def later():
            calls.append("network")
            return [{"url":"extra"}]
        iterator=iter_stock_candidates([lambda:[{"url":"first"},{"url":"second"}],later],set(),3,
                                      stop_after_provider=lambda:True)
        self.assertEqual([x["url"] for x in iterator],["first","second"])
        self.assertEqual(calls,[])

    def test_bounded_extra_acquisition_and_cloud_disabled(self):
        budget=MotionSelectionBudget(True)
        self.assertEqual([budget.reserve_alternative() for _ in range(5)],[True,True,True,True,False])
        self.assertFalse(MotionSelectionBudget(False).reserve_alternative())
