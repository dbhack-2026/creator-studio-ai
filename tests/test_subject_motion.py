"""Offline controls for object-space choreography and generic clip packaging."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw
from creator_studio.local_originals import package_animations
from tools.subject_motion import validate_keyframes

VALID = ((0., (0., 0., 0.), (0., 0., 0.)),
         (1., (0., 0., .5), (0., .5, 0.)))


class SubjectMotionTests(unittest.TestCase):
    def test_validation(self):
        self.assertEqual(validate_keyframes(VALID, 12), [1, 24])
        for bad in (VALID[:1], ((.2, *VALID[0][1:]), VALID[1]),
                    (VALID[0], (1., (float("nan"), 0., 0.), (0., 0., 0.)))):
            with self.assertRaises(ValueError):
                validate_keyframes(bad, 12)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_bounded_four_topic_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "animation").mkdir()
            items, shots = [], []
            for topic, color in (("technology", "cyan"), ("science", "orange"), ("travel", "white"), ("finance", "yellow")):
                items.append({"source": topic, "file": topic+".png", "license": "original",
                              "tags": topic, "composition_id": topic})
                shots.append({"asset_id": topic, "prefix": topic+"-"})
                for i in range(1, 25):
                    image = Image.new("RGB", (96, 96), "#162433")
                    ImageDraw.Draw(image).rectangle((i, 30, i+22, 57), fill=color)
                    image.save(root/"animation"/f"{topic}-{i:04d}.png")
            (root/"manifest.json").write_text(json.dumps(items))
            package_animations(root, 12, shots[:3])
            (root/"manifest.json").write_text(json.dumps(items))
            with self.assertRaises(ValueError):
                package_animations(root, 12, shots)
            with self.assertRaises(ValueError):
                package_animations(root, 18, shots, extended=True)
            with self.assertRaises(ValueError):
                package_animations(root, 12, shots + [shots[0]], extended=True)
            package_animations(root, 12, list(reversed(shots)), extended=True)
            actual = json.loads((root/"manifest.json").read_text())
            for old, new in zip(items, actual):
                self.assertEqual(new["source"], old["source"]+":motion")
                self.assertEqual(new["license"], old["license"])
                self.assertEqual(new["composition_id"], old["composition_id"])
                result = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
                    "stream=codec_name,r_frame_rate,duration", "-of", "json", str(root/new["file"])])
                stream = json.loads(result)["streams"][0]
                self.assertEqual(stream["codec_name"], "h264")
                self.assertEqual(stream["r_frame_rate"], "30/1")
                self.assertAlmostEqual(float(stream["duration"]), 2.)
            with self.assertRaises(ValueError):
                package_animations(root, 18, shots)
            with self.assertRaises(ValueError):
                package_animations(root, 12, [{"asset_id":"x","prefix":"../bad-"}])


if __name__ == "__main__":
    unittest.main()
