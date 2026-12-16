"""Actual encoded source/exports with static openings and moving later intervals."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from PIL import ImageStat
from creator_studio.engine import render
from creator_studio.motion_selection import MotionSelectionBudget
from test_frame_motion import render_fixture


def voice(text, path, *args, **kwargs):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "sine=frequency=220:duration=3", "-ar", "24000", str(path)], check=True)


def combine(path, static, motion):
    # Same encoding in both halves; mark the opening as semantically unrelated
    # in the negative test by using a distinct near-black still frame.
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(static), "-i", str(motion),
                    "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]",
                    "-map", "[v]", "-c:v", "libx264", "-threads", "1", str(path)], check=True)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class IntervalTests(unittest.TestCase):
    def test_cross_topic_actual_edit_and_relevance(self):
        # Synthetic visual controls and a deterministic pixel-based test scorer,
        # not real footage/CLIP quality or neural audio.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for index, topic in enumerate(("battery technology", "volcanic eruption", "mountain railway")):
                with self.subTest(topic=topic):
                    static, moving, source = (root / f"{index}-{name}.mp4" for name in ("static", "motion", "source"))
                    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                                    "color=c=black:s=192x192:r=12:d=4", "-c:v", "libx264",
                                    "-threads", "1", str(static)], check=True)
                    render_fixture(moving, index, "subject")
                    combine(source, static, moving)
                    item = {"url":"https://upload.wikimedia.org/wikipedia/commons/test.mp4",
                            "source":"https://commons.wikimedia.org/wiki/File:fixture.mp4",
                            "license":"CC0", "license_url":"https://creativecommons.org/publicdomain/zero/1.0/",
                            "photographer":"Fixture creator", "kind":"video", "provider":"commons"}
                    spec = {"title":topic, "format":"landscape", "stock":True,
                            "scenes":[{"query":topic, "heading":topic, "narration":topic+" in motion."}]}
                    env = {"CREATOR_CLOUD":"0", "CREATOR_COMMONS":"1", "CREATOR_COMMONS_LICENSE_DISCOVERY":"0",
                           "CREATOR_OPENVERSE":"0", "CREATOR_ARCHIVE":"0", "CREATOR_LOCAL_MEDIA":"",
                           "CREATOR_STUDIO_MEDIA":"", "CREATOR_SEMANTIC_MODEL":"fixture",
                           "CREATOR_MOTION_SELECTION":"1"}
                    def copy_clip(url, target, **kwargs):
                        shutil.copyfile(source, target)
                    def score(image, query):
                        return .5 if ImageStat.Stat(image.convert("L")).mean[0] > 20 else .1
                    results = []
                    for enabled in ("0", "1"):
                        with patch.dict(os.environ,{**env,"CREATOR_INTERVAL_SELECTION":enabled}), \
                             patch("creator_studio.engine.speak",voice), \
                             patch("creator_studio.engine.SemanticVerifier") as verifier, \
                             patch("creator_studio.engine.search_stock",return_value=[]), \
                             patch("creator_studio.engine.pexels.discover",return_value=[]), \
                             patch("creator_studio.engine.commons.discover",return_value=[]), \
                             patch("creator_studio.engine.commons.discover_video",return_value=[item]), \
                             patch("creator_studio.engine.commons.download",side_effect=copy_clip):
                            verifier.return_value.score.side_effect=score
                            results.append(render(spec,root/f"{index}-{enabled}",360))
                    before, after = results
                    shot = after["visual_sources"][0]
                    self.assertNotEqual(before["visual_sources"][0]["kind"],"stock_footage")
                    self.assertEqual(shot["kind"],"stock_footage")
                    self.assertGreaterEqual(shot["source_start_seconds"],4.)
                    self.assertTrue(shot["semantic_evidence"]["accepted"])
                    self.assertFalse(shot["source_interval_attempts"][0]["accepted"])
                    self.assertEqual(len(after["credits"]),1)
                    self.assertEqual(shot["asset_license"],"CC0")
                    self.assertGreater(after["frame_motion_review"]["candidate_screen_fraction"],.5)
                    self.assertAlmostEqual(before["duration"],after["duration"],delta=.1)
                    print(topic, "footage",before["visual_sources"][0]["kind"],"->",shot["kind"],
                          "start",shot["source_start_seconds"],"motion",
                          before["frame_motion_review"]["candidate_screen_fraction"],"->",
                          after["frame_motion_review"]["candidate_screen_fraction"],flush=True)
                    # Unrelated footage at ALL offsets must still fail closed.
                    with patch.dict(os.environ,{**env,"CREATOR_INTERVAL_SELECTION":"1"}), \
                         patch("creator_studio.engine.speak",voice), \
                         patch("creator_studio.engine.SemanticVerifier") as verifier, \
                         patch("creator_studio.engine.search_stock",return_value=[]), \
                         patch("creator_studio.engine.pexels.discover",return_value=[]), \
                         patch("creator_studio.engine.commons.discover",return_value=[]), \
                         patch("creator_studio.engine.commons.discover_video",return_value=[item]), \
                         patch("creator_studio.engine.commons.download",side_effect=copy_clip):
                        verifier.return_value.score.return_value=.1
                        negative=render(spec,root/f"{index}-negative",360)
                    self.assertNotEqual(negative["visual_sources"][0]["kind"],"stock_footage")
                    self.assertEqual(negative["credits"],[])

    def test_interval_budget_and_short_clip(self):
        from creator_studio.motion_selection import select_verified_interval
        budget=MotionSelectionBudget(True)
        self.assertEqual([budget.reserve_interval() for _ in range(5)],[True]*4+[False])
        checked=[]
        budget=MotionSelectionBudget(True)
        best, attempts=select_verified_interval("unused",3.2,3,(640,360),budget,
                        lambda t: checked.append(t) or {"accepted":False},allow_alternates=True)
        self.assertIsNone(best)
        self.assertEqual(checked,[0.])
        self.assertEqual(len(attempts),1)
        self.assertFalse(MotionSelectionBudget(False).reserve_interval())


    def test_preserve_verified_opening_if_later_candidates_fail(self):
        from creator_studio.motion_selection import select_verified_interval
        budget=MotionSelectionBudget(True)
        with patch.object(budget, "assess", return_value={"candidate_fraction":.1}) as assess:
            best, attempts=select_verified_interval("unused",8,3,(640,360),budget,
                    lambda t: {"accepted":t==0},allow_alternates=True)
        self.assertEqual(best[0],0.)
        self.assertEqual([a["accepted"] for a in attempts],[True,False,False])
        self.assertEqual(assess.call_count,1)

    def test_commons_non_media_or_partial_download_is_rejected(self):
        from creator_studio import commons
        url="https://upload.wikimedia.org/wikipedia/commons/test.mp4"
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/"clip.mp4"
            for status, headers, payload in (
                (429,{"Content-Type":"text/html"},b"rate limited"),
                (200,{"Content-Type":"image/jpeg"},b"wrong type"),
                (200,{"Content-Type":"video/mp4","Content-Length":"20"},b"short"),
                (200,{"Content-Type":"video/mp4"},b""),
                (200,{"Content-Type":"video/mp4","Content-Length":str(81*1024*1024)},b""),
            ):
                with self.subTest(status=status,headers=headers):
                    reply=Mock(status_code=status,headers=headers)
                    reply.__enter__=Mock(return_value=reply)
                    reply.__exit__=Mock(return_value=False)
                    reply.iter_content.return_value=[payload]
                    with patch.object(commons.requests,"get",return_value=reply) as get:
                        with self.assertRaises(ValueError):
                            commons.download(url,target,video=True)
                        self.assertFalse(get.call_args.kwargs["allow_redirects"])
                    self.assertFalse(target.exists())


if __name__=="__main__":
    unittest.main()
