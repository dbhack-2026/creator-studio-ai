import random
import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from creator_studio.cinematic_preflight import assess


class CinematicPreflightTests(unittest.TestCase):
    def _video(self, root, name, size, noisy=False):
        img = Image.new("L", size, 120)
        if noisy:
            rng = random.Random(27)
            img.putdata([120+rng.randrange(-24,25) for _ in range(size[0]*size[1])])
        image = root/(name+".png")
        img.save(image)
        output = root/(name+".mp4")
        subprocess.run(["ffmpeg","-v","error","-y","-loop","1","-i",str(image),
                        "-t","2","-r","24","-c:v","libx264","-crf","16",
                        "-pix_fmt","yuv420p","-threads","1",str(output)], check=True, timeout=30)
        return output

    def test_grain_diagnostic_and_resolution_floor(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            clean=self._video(root,"clean",(1280,720))
            grain=self._video(root,"grain",(640,360),True)
            a=assess(clean)
            b=assess(grain)
            self.assertEqual(a["status"],"review_required")
            self.assertEqual(a["grain_signal"],"not_flagged")
            self.assertFalse(a["professional_quality_verified"])
            self.assertEqual(b["status"],"blocked")
            self.assertIn("native_resolution_below_720p",b["blocking_findings"])
            self.assertEqual(b["grain_signal"],"high_frequency_candidate")
            self.assertEqual(assess(clean,output_size=(720,1280))["status"],"blocked")
