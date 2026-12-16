"""Real encoded before/after control for source-neutral moving shot priority."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from creator_studio.engine import render, preferred_studio_motion
from creator_studio.motion_selection import MotionSelectionBudget
from test_frame_motion import render_fixture


def voice(text,path,*args,**kwargs):
    subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i",
                    "sine=frequency=220:duration=3","-ar","24000",str(path)],check=True)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class PreferredMotionTests(unittest.TestCase):
    def test_cross_topic_moving_original_beats_static_external_photo(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            photo=root/"photo.png"
            Image.new("RGB",(192,192),"#586d85").save(photo)
            for i, topic in enumerate(("battery technology","volcanic eruption","mountain railway")):
                with self.subTest(topic=topic):
                    studio=root/f"studio-{i}"
                    studio.mkdir()
                    render_fixture(studio/"motion.mp4",i,"subject")
                    render_fixture(studio/"static.mp4",i,"static")
                    item={"file":"motion.mp4","source":f"original:{topic}","photographer":"Fixture",
                            "license":"original","visual_type":"studio_3d","tags":topic,"duration":4}
                    manifest=studio/"manifest.json"
                    manifest.write_text(json.dumps([item]))
                    stock={"url":"https://upload.wikimedia.org/wikipedia/commons/test.png",
                           "source":"https://commons.wikimedia.org/wiki/File:fixture.png",
                           "license":"CC0","license_url":"https://creativecommons.org/publicdomain/zero/1.0/",
                           "photographer":"Fixture","kind":"image","provider":"commons"}
                    env={"CREATOR_CLOUD":"0","CREATOR_COMMONS":"1","CREATOR_COMMONS_LICENSE_DISCOVERY":"0",
                         "CREATOR_OPENVERSE":"0","CREATOR_ARCHIVE":"0","CREATOR_LOCAL_MEDIA":"",
                         "CREATOR_STUDIO_MEDIA":str(studio),"CREATOR_SEMANTIC_MODEL":"fixture",
                         "CREATOR_MOTION_SELECTION":"1","CREATOR_INTERVAL_SELECTION":"0"}
                    spec={"title":topic,"format":"landscape","stock":True,
                          "scenes":[{"query":topic,"heading":topic,"narration":topic+" in motion."}]}
                    results=[]
                    for enabled in ("0","1"):
                        with patch.dict(os.environ,{**env,"CREATOR_PREFER_STUDIO_MOTION":enabled}), \
                             patch("creator_studio.engine.speak",voice), \
                             patch("creator_studio.engine.SemanticVerifier") as verifier, \
                             patch("creator_studio.engine.search_stock",return_value=[]), \
                             patch("creator_studio.engine.pexels.discover",return_value=[]), \
                             patch("creator_studio.engine.commons.discover_video",return_value=[]), \
                             patch("creator_studio.engine.commons.discover",return_value=[stock]) as search, \
                             patch("creator_studio.engine.commons.download",side_effect=lambda url,target,**kw: shutil.copyfile(photo,target)):
                            verifier.return_value.score.return_value=.5
                            results.append(render(spec,root/f"out-{i}-{enabled}",360))
                            self.assertEqual(search.called,enabled=="0")
                    before,after=results
                    self.assertEqual(before["visual_sources"][0]["kind"],"licensed_photo")
                    self.assertEqual(after["visual_sources"][0]["kind"],"original_3d")
                    self.assertTrue(after["visual_sources"][0]["animated_3d"])
                    self.assertEqual(len(after["credits"]),1)
                    self.assertGreater(after["frame_motion_review"]["candidate_screen_fraction"],.5)
                    self.assertAlmostEqual(before["duration"],after["duration"],delta=.1)
                    print(topic,before["frame_motion_review"]["candidate_screen_fraction"],"->",
                          after["frame_motion_review"]["candidate_screen_fraction"],flush=True)
                    # Static labeled-as-motion and unrelated originals may not jump
                    # ahead of photos; legacy fallback remains available.
                    manifest.write_text(json.dumps([{**item,"file":"static.mp4","_preflight_motion":{"status":"sampled","candidate_fraction":1.0}}]))
                    from creator_studio.local_media import local_candidates
                    self.assertNotIn("_preflight_motion",local_candidates(studio,topic)[0])
                    self.assertEqual(preferred_studio_motion(studio,topic,3,(640,360),MotionSelectionBudget(True)),[])
                    manifest.write_text(json.dumps([{**item,"tags":"unrelated bus"}]))
                    self.assertEqual(preferred_studio_motion(studio,topic,3,(640,360),MotionSelectionBudget(True)),[])
                    self.assertEqual(preferred_studio_motion(studio,topic,3,(640,360),MotionSelectionBudget(False)),[])


if __name__=="__main__":
    unittest.main()
