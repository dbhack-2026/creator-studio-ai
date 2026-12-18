"""Exercise actual authored character clips through the existing render pipeline."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from creator_studio.character_motion import DIRECTIONS, encode_clip, frame
from creator_studio.engine import render
from creator_studio.continuity import sample_jumps
from creator_studio.local_media import local_candidates


def voice(text, path, *args, **kwargs):
    subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i",
                    "sine=frequency=220:duration=4","-ar","24000",str(path)],check=True)


class CharacterMotionTests(unittest.TestCase):
    def test_authored_subjects_only(self):
        with self.assertRaises(ValueError):
            frame("unsupported",.5)
        with self.assertRaises(ValueError):
            frame("walking",1.1)
        for direction in DIRECTIONS.values():
            self.assertNotEqual(frame(direction,0).tobytes(),frame(direction,.4).tobytes())

    def test_generation_only_matches_requested_subject(self):
        from creator_studio.concept_media import generate
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with patch("creator_studio.character_motion.encode_clip") as encode:
                generate(root/"unmatched",animate_characters=True,subjects=["mountain railway"])
                encode.assert_not_called()
                generate(root/"matched",animate_characters=True,subjects=["city street pedestrian"])
                encode.assert_called_once()
                manifest=json.loads((root/"matched"/"manifest.json").read_text())
                animated=[x for x in manifest if x.get("visual_type")=="character_animation"]
                self.assertEqual(len(animated),1)
                self.assertEqual(animated[0]["tags"],"city street pedestrian")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_encoded_illustration_not_photographic_footage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for i,(subject,direction) in enumerate(DIRECTIONS.items()):
                reports=[]
                for freeze in (True,False):
                    media=root/f"media-{i}-{freeze}"
                    media.mkdir()
                    encode_clip(media/"cutaway.mp4",direction,freeze=freeze)
                    item={"file":"cutaway.mp4","source":"original:character:"+direction,
                          "photographer":"Fixture","license":"original","visual_type":"character_animation",
                          "tags":subject,"duration":4.}
                    (media/"manifest.json").write_text(json.dumps([item]))
                    self.assertFalse(local_candidates(media,"mountain railway"))
                    out=root/f"output-{i}-{freeze}"
                    env={"CREATOR_CLOUD":"0","CREATOR_COMMONS":"0","CREATOR_ARCHIVE":"0",
                         "CREATOR_OPENVERSE":"0","CREATOR_LOCAL_MEDIA":str(media),
                         "CREATOR_STUDIO_MEDIA":"","CREATOR_SEMANTIC_MODEL":"",
                         "CREATOR_MOTION_SELECTION":"0","CREATOR_PREFER_STUDIO_MOTION":"0"}
                    spec={"title":subject,"format":"vertical","stock":True,
                          "scenes":[{"query":subject,"heading":subject,"narration":subject+" in context."}]}
                    with patch.dict(os.environ,env),patch("creator_studio.engine.speak",voice), \
                         patch("creator_studio.engine.search_stock",return_value=[]), \
                         patch("creator_studio.engine.pexels.discover",return_value=[]):
                        report=render(spec,out,360)
                    shot=report["visual_sources"][0]
                    self.assertEqual(shot["kind"],"original_illustration")
                    self.assertTrue(shot["animated_illustration"])
                    self.assertFalse(shot["playback_plan"]["loops"])
                    self.assertEqual(report["editorial_review"]["external_shots"],0)
                    self.assertEqual(report["frame_motion_review"]["candidate_seconds"],0)
                    self.assertIn("insufficient_verified_footage_or_animated_3d",report["presentation_review"]["blockers"])
                    subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(out/"final.mp4"),"-f","null","-"],check=True)
                    self.assertEqual(sample_jumps(out/"final.mp4",0,4)["jump_count"],0)
                    reports.append(report)
                before,after=reports
                self.assertAlmostEqual(before["duration"],after["duration"],delta=.1)
                self.assertEqual(before["credits"],after["credits"])
                a=before["frame_motion_review"]["animated_illustration_candidate_seconds"]
                b=after["frame_motion_review"]["animated_illustration_candidate_seconds"]
                print(subject,"illustrated motion",a,"->",b,flush=True)
                self.assertGreater(b,a)

if __name__ == "__main__":
    unittest.main()
