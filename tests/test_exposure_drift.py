import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from creator_studio.exposure_drift import assess_video


class ExposureDriftTest(unittest.TestCase):
    def test_stable_and_abrupt_contrast_drift_from_real_mp4(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for kind in ("stable","drift"):
                folder=root/kind;folder.mkdir()
                for i in range(14):
                    a,b=(70,150) if kind=="stable" or i<7 else (5,220)
                    im=Image.new("L",(320,180),a)
                    im.paste(b,(160,0,320,180))
                    im.save(folder/f"{i:03}.png")
                video=root/f"{kind}.mp4"
                subprocess.run(["ffmpeg","-v","error","-framerate","7","-i",str(folder/"%03d.png"),
                    "-c:v","libx264","-pix_fmt","yuv420p","-threads","1",str(video)],check=True,timeout=30)
                r=assess_video(video,0,2,7)
                self.assertEqual(r["samples"],14)
                self.assertFalse(r["quality_verified"])
                if kind=="stable":
                    self.assertEqual(r["status"],"not_flagged")
                else:
                    self.assertEqual(r["status"],"review_candidate")
                    self.assertIn("contrast_span_change",r["findings"])
                    self.assertIn("adjacent_luma_jump",r["findings"])
            self.assertEqual(assess_video(root/"missing.mp4",0,2,7)["status"],"evidence_unavailable")
            self.assertEqual(assess_video(video,0,100,7)["status"],"evidence_unavailable")
