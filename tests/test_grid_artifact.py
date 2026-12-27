import random
import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from creator_studio.grid_artifact import inspect_frame, assess_video


def fixture(kind, size=(384,256)):
    w,h=size
    randomizer=random.Random(38)
    pixels=[]
    for y in range(h):
        for x in range(w):
            base=70+(x*70//w)+(y*35//h)
            jitter=randomizer.randrange(-8,9)
            v=base+jitter
            if kind in ("grid","shifted") or (kind=="patch" and x<w//3 and y<h//3) or (kind=="moderate" and x<w*.4):
                phase=(x//48+y//48)%2 if kind=="shifted" else 0
                p=55 if (x//2+y//2+phase)%2 else -55
                pixels.append((v+p,v-p//2,v+p//2))
            else:
                pixels.append((v,v+5,v+10))
    im=Image.new("RGB",size); im.putdata(pixels)
    return im


class GridArtifactTest(unittest.TestCase):
    def test_native_corruption_and_local_pattern(self):
        self.assertTrue(inspect_frame(fixture("grid"))["candidate"])
        self.assertFalse(inspect_frame(fixture("clean"))["suspect"])
        self.assertFalse(inspect_frame(fixture("patch"))["suspect"])
        shifted=inspect_frame(fixture("shifted"))
        self.assertTrue(shifted["suspect"],shifted)
        self.assertTrue(shifted["local_suspect"],shifted)
        self.assertLess(shifted["coherent_tile_fraction"],.75,shifted)
        moderate=inspect_frame(fixture("moderate"))
        self.assertFalse(moderate["candidate"])
        self.assertTrue(moderate["suspect"])

    def test_actual_h264_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for kind,expected in [("grid","grid_candidate"),("shifted","grid_candidate"),("moderate","grid_candidate"),("clean","not_flagged"),("patch","not_flagged")]:
                png=root/(kind+".png"); video=root/(kind+".mp4")
                fixture(kind,(640,360)).save(png)
                subprocess.run(["ffmpeg","-v","error","-loop","1","-i",str(png),"-t","1",
                               "-r","24","-pix_fmt","yuv420p","-c:v","libx264","-threads","1",
                               str(video)],check=True,timeout=30)
                report=assess_video(video,0,1,(640,360))
                self.assertEqual(report["status"],expected,report)
                self.assertFalse(report["quality_verified"])
                if kind in ("moderate","shifted"):
                    self.assertEqual(report["flagged_samples"],0)
                    self.assertEqual(report["suspect_samples"],3)
            self.assertEqual(assess_video(root/"missing.mp4",0,1,(640,360))["status"],"evidence_unavailable")

