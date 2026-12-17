"""Decoded before/after window selection controls; no external assets or models."""
import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from creator_studio import hybrid_footage as hf, web_handoff
from test_hybrid_footage import PixelFixtureVerifier
from test_mixed_studio import TOPICS, source_clip


class FootageSegmentsTests(unittest.TestCase):
    def test_windows_bound(self):
        self.assertEqual(hf._segment_starts(4,4), [0])
        self.assertEqual(hf._segment_starts(4.99,4), [0])
        self.assertEqual(hf._segment_starts(12.02,4), [0,7.866666666666666])
        for d in (float("nan"),float("inf"),3.9,600):
            with self.assertRaises(ValueError):
                hf._segment_starts(d,4)

    def test_actual_late_subject_and_all_wrong(self):
        for idx,(topic,_,__) in enumerate(TOPICS + (("currency exchange","coin","bank"),)):
            with self.subTest(topic=topic), tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                # Actual moving subject appears after a dark unrelated intro.
                original,_=source_clip(root,topic,idx)
                fallback=root/"fallback.mp4"
                source=root/"source.mp4"
                subprocess.run(["ffmpeg","-v","error","-y","-i",str(original),"-vf",
                                "scale=540:960,fps=30","-c:v","libx264","-threads","2",str(fallback)],check=True)
                dark=root/"dark.mp4"
                subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=c=0x18222e:s=540x960:r=30:d=4",
                                "-c:v","libx264","-threads","2",str(dark)],check=True)
                subprocess.run(["ffmpeg","-v","error","-y","-i",str(dark),"-i",str(fallback),"-filter_complex",
                                "[0:v][1:v]concat=n=2:v=1:a=0","-c:v","libx264","-threads","2",str(source)],check=True)
                narration=f"The subject is {topic}."
                scene={"query":topic,"narration":narration}
                manifest=root/"handoff.json"
                manifest.write_text(json.dumps({"version":1,"items":[{"status":"operator_reviewed",
                    "source":f"https://www.pexels.com/video/fixture-{idx+100}/","license":"Pexels License",
                    "license_url":"https://www.pexels.com/license/","acquisition":"official_download",
                    "restrictions_cleared":True,"creator":"Synthetic fixture","shot_key":web_handoff.shot_key(topic,narration),
                    "sha256":hashlib.sha256(source.read_bytes()).hexdigest(),"file":source.name,"title":topic}]}))
                entries=web_handoff.load_handoff(manifest)
                # Static fallback is a valid decoded baseline with no motion.
                before=root/"before.mp4"; output=root/"selected.mp4"
                verifier=PixelFixtureVerifier({topic,narration})
                with patch.object(hf,"MAX_SEGMENTS",1):
                    match,_,audit=hf.choose_footage(entries,scene,verifier,set(),dark,before,4,(360,640))
                self.assertIsNone(match)
                self.assertEqual(audit["attempts"][0]["stage"],"semantics")
                self.assertFalse(before.exists())
                match,evidence,audit=hf.choose_footage(entries,scene,verifier,set(),dark,output,4,(360,640))
                self.assertIsNotNone(match)
                self.assertTrue(evidence["accepted"])
                self.assertAlmostEqual(audit["source_start_seconds"],3.833333,places=5)
                self.assertAlmostEqual(audit["source_end_seconds"],7.833333,places=5)
                self.assertEqual(len(audit["attempts"][0]["segments"]),2)
                self.assertGreaterEqual(audit["attempts"][0]["candidate_seconds"],2.4)
                subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(output),"-f","null","-"],check=True)
                print(topic,"initial rejected; late window",audit["source_start_seconds"],audit["attempts"][0]["candidate_seconds"],flush=True)
                bad=root/"bad.mp4"
                match,_,audit=hf.choose_footage(entries,scene,PixelFixtureVerifier(set()),set(),dark,bad,4,(360,640))
                self.assertIsNone(match)
                self.assertEqual(len(audit["attempts"][0]["segments"]),2)
                self.assertFalse(bad.exists())


if __name__=="__main__":
    unittest.main()
