"""Actual source-loop regression: single-play original animations, no metric games."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from creator_studio.continuity import original_playback, review_original_continuity
from creator_studio.engine import render
from test_frame_motion import render_fixture


def voice(text,path,*args,**kwargs):
    subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i",
                    "sine=frequency=220:duration=5","-ar","24000",str(path)],check=True)


class OriginalContinuityTests(unittest.TestCase):
    def test_plan_bounded(self):
        _, p = original_playback(2,5)
        self.assertEqual(p["stretch_factor"],2)
        self.assertEqual(p["planned_hold_seconds"],1)
        self.assertFalse(p["loops"])
        self.assertEqual(original_playback(4,3)[1]["stretch_factor"],1)
        for args in ((0,3),(2,float("nan")),(True,3)):
            with self.assertRaises(ValueError):
                original_playback(*args)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_actual_cross_topic_loop_resets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for i,topic in enumerate(("battery technology","volcanic eruption","mountain railway")):
                with self.subTest(topic=topic):
                    media=root/topic
                    media.mkdir()
                    src=media/"long.mp4"
                    render_fixture(src,i,"subject")
                    subprocess.run(["ffmpeg","-v","error","-y","-i",str(src),"-t","2","-c:v","libx264","-threads","1",str(media/"motion.mp4")],check=True)
                    item={"file":"motion.mp4","source":f"original:{topic}","photographer":"Fixture",
                          "license":"original","visual_type":"studio_3d","tags":topic,"duration":2}
                    (media/"manifest.json").write_text(json.dumps([item]))
                    spec={"title":topic,"format":"landscape","stock":True,
                          "scenes":[{"query":topic,"heading":topic,"narration":topic+" in motion."}]}
                    env={"CREATOR_CLOUD":"0","CREATOR_COMMONS":"0","CREATOR_ARCHIVE":"0",
                         "CREATOR_OPENVERSE":"0","CREATOR_LOCAL_MEDIA":"","CREATOR_STUDIO_MEDIA":str(media),
                         "CREATOR_SEMANTIC_MODEL":"","CREATOR_MOTION_SELECTION":"0","CREATOR_PREFER_STUDIO_MOTION":"0"}
                    results=[]
                    for enabled in ("0","1"):
                        out=root/f"render-{i}-{enabled}"
                        with patch.dict(os.environ,{**env,"CREATOR_CONTINUOUS_ORIGINAL_MOTION":enabled}), \
                             patch("creator_studio.engine.speak",voice), \
                             patch("creator_studio.engine.search_stock",return_value=[]), \
                             patch("creator_studio.engine.pexels.discover",return_value=[]):
                            report=render(spec,out,360)
                        audit=review_original_continuity(out/"final.mp4",report["visual_sources"],report["duration"])
                        self.assertEqual(audit["status"],"sampled")
                        results.append((report,audit))
                    (before,b),(after,a)=results
                    self.assertGreaterEqual(b["jump_count"],1)
                    self.assertEqual(a["jump_count"],0)
                    self.assertAlmostEqual(before["duration"],after["duration"],delta=.1)
                    self.assertEqual(before["credits"],after["credits"])
                    self.assertEqual(after["visual_sources"][0]["playback_plan"]["planned_hold_seconds"],1)
                    self.assertEqual(after["continuity_review"],a)
                    self.assertFalse(a["loop_identity_verified"])
                    print(topic,"jumps",b["jump_count"],"->",a["jump_count"],"motion",
                          before["frame_motion_review"]["candidate_seconds"],"->",after["frame_motion_review"]["candidate_seconds"],flush=True)

    def test_presentation_flags_candidate_jumps(self):
        from creator_studio.editorial import assess_presentation
        shots=[{"kind":"original_3d","animated_3d":True,"duration_seconds":4}]
        motion={"status":"sampled","candidate_screen_fraction":.75}
        review=assess_presentation(shots,narration_engine="kokoro",frame_motion=motion,
                continuity={"status":"sampled","eligible_shots":1,"jump_count":1})
        self.assertIn("original_motion_continuity_review_required",review["blockers"])
        self.assertEqual(review["status"],"needs_editorial_work")
        missing=assess_presentation(shots,narration_engine="kokoro",frame_motion=motion,
                                    continuity={"status":"insufficient_timeline_evidence","jump_count":None})
        self.assertIn("missing_original_motion_continuity_evidence",missing["blockers"])

    def test_missing_export_is_not_clear(self):
        r=review_original_continuity("nonexistent.mp4",[{"kind":"original_3d","animated_3d":True,"duration_seconds":4}],4)
        self.assertIsNone(r["jump_count"])
        self.assertTrue(r["requires_human_review"])


if __name__=="__main__":
    unittest.main()
