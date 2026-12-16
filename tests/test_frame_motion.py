import random
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw
from creator_studio.frame_motion import review_export_motion
from creator_studio.editorial import assess_presentation


def render_fixture(path, topic, mode):
    rng=random.Random(120+topic)
    base=Image.new("L",(192,192),40)
    draw=ImageDraw.Draw(base)
    for _ in range(180):
        x,y=rng.randrange(192),rng.randrange(192)
        draw.rectangle((x,y,x+rng.randrange(4,14),y+rng.randrange(4,14)),fill=rng.randrange(60,160))
    frames=[]
    for i in range(48):
        frame=base.copy()
        if mode=="camera":
            scale=1-i*.003
            frame=base.transform(base.size,Image.Transform.AFFINE,(scale,0,96*(1-scale)+i*.4,0,scale,96*(1-scale)),resample=Image.Resampling.BILINEAR)
        elif mode=="subject":
            x=32+i*2.4
            d=ImageDraw.Draw(frame)
            if topic==0: # moving rectangular battery fixture
                d.rectangle((x,68,x+40,115),fill=245)
            elif topic==1: # rising/flowing circular science fixture
                d.ellipse((x,65,x+47,118),fill=235)
            else: # train-like moving silhouette
                d.rounded_rectangle((x,72,x+54,114),radius=7,fill=250)
        elif mode=="annotation":
            ImageDraw.Draw(frame).rectangle((12+i*2,6,55+i*2,36),fill=240)
        frames.append(frame.tobytes())
    subprocess.run(["ffmpeg","-nostdin","-v","error","-y","-f","rawvideo","-pix_fmt","gray",
                    "-s","192x192","-r","12","-i","pipe:0","-c:v","libx264","-threads","1","-pix_fmt","yuv420p",str(path)],
                   input=b"".join(frames),check=True,timeout=30)


@unittest.skipUnless(shutil.which("ffmpeg"),"FFmpeg is required")
class FrameMotionTests(unittest.TestCase):
    def test_actual_encoded_cross_topic_motion_discrimination(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            # Same background, duration, FPS, codec, and asset declaration.
            for topic,name in enumerate(("technology","science","travel")):
                for mode in ("static","camera","annotation","subject"):
                    with self.subTest(topic=name,mode=mode):
                        path=root/f"{name}-{mode}.mp4"
                        render_fixture(path,topic,mode)
                        shot={"kind":"original_3d","animated_3d":True,"duration_seconds":4}
                        report=review_export_motion(path,[shot],4)
                        self.assertEqual(report["status"],"sampled")
                        self.assertLessEqual(report["shots"][0]["sample_count"],12)
                        fraction=report["candidate_screen_fraction"]
                        print(name,mode,fraction)
                        if mode=="subject":
                            self.assertGreaterEqual(fraction,.60)
                        else:
                            self.assertLess(fraction,.20)
                        self.assertFalse(report["purposeful_motion_verified"])

    def test_no_metadata_only_or_missing_export_acceptance(self):
        shot={"kind":"original_3d","animated_3d":True,"duration_seconds":4}
        report=assess_presentation([shot],narration_engine="kokoro")
        self.assertIn("missing_independent_frame_motion_evidence",report["blockers"])
        self.assertEqual(review_export_motion("absent.mp4",[shot],4)["status"],"export_unavailable")
        self.assertEqual(review_export_motion("absent.mp4",[shot],40)["status"],"insufficient_timeline_evidence")
