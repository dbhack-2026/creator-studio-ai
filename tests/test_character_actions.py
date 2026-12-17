"""Actual encoded comparisons for explicit character action staging."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from creator_studio.hybrid import validate_explainer, draw_frame, render_explainer, identity
from creator_studio.frame_motion import sample_shot

CASES = (
    ("technology", "battery", "bulb", "compare"),
    ("science", "volcano", "lava", "inspect"),
    ("travel", "map", "train", "present"),
)

class CharacterActionTests(unittest.TestCase):
    def test_action_contract(self):
        base = {"intent":"interaction","subject":"battery","target":"bulb"}
        self.assertEqual(validate_explainer(base), base)
        for action in ("compare","inspect","present"):
            direction = {**base,"action":action}
            self.assertEqual(validate_explainer(direction), direction)
            self.assertNotEqual(identity(direction), identity(base))
        for direction in ({**base,"action":"arbitrary"}, {**base,"action":[]},
                          {"intent":"spatial","subject":"train","target":"station","action":"inspect"},
                          {"intent":"cause_effect","subject":"battery","target":"bulb","action":"compare"}):
            with self.assertRaises(ValueError):
                validate_explainer(direction)
        # Staging must actually change decoded artwork, not just declared identity.
        frames = [draw_frame({**base,"action":action},(360,640),.4).tobytes()
                  for action in ("compare","inspect","present")]
        self.assertEqual(len(set(frames)),3)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_same_duration_encoded_cross_topic(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for topic,subject,target,action in CASES:
                with self.subTest(topic=topic):
                    before={"intent":"interaction","subject":subject,"target":target}
                    evidence=[]
                    for label,plan in (("before",before),("after",{**before,"action":action})):
                        raw=root/f"{topic}-{label}-raw.mp4"
                        video=root/f"{topic}-{label}.mp4"
                        self.assertEqual(render_explainer(plan,raw,(360,640),4.5),135)
                        # Identical synthetic audio and reserved caption band in both controls.
                        subprocess.run(["ffmpeg","-y","-v","error","-i",str(raw),"-f","lavfi","-i",
                            "sine=frequency=440:duration=4.5","-vf",
                            "drawbox=y=ih-90:w=iw:h=90:color=black@0.7:t=fill",
                            "-c:v","libx264","-threads","2","-c:a","aac","-shortest",str(video)],
                            check=True,timeout=30)
                        subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(video),
                            "-f","null","-"],check=True,timeout=30)
                        report=sample_shot(video,0,4.5)
                        self.assertEqual(report["status"],"sampled")
                        evidence.append(report["candidate_seconds"])
                    print(topic,"decoded localized candidate seconds:",evidence,flush=True)
                    # All actions have sustained local motion; do not require or claim
                    # uniform gains on every fixture or certify purposeful motion.
                    self.assertGreater(evidence[1],0.)
