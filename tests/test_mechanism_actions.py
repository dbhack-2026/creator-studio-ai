"""Decoded visual-state checks for bounded authored mechanism diagrams."""
import io
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from creator_studio.hybrid import validate_explainer, render_explainer, identity
from creator_studio.frame_motion import sample_shot

# Expected state transitions in normalized 540x960 diagram coordinates.
CASES = (
    ("technology", "battery", "chip", "power", (427,429), "#27877d", "#f6bc66"),
    ("science", "volcano", "lava", "eruption", (270,360), "#6e4341", "#d96e58"),
    ("travel", "train", "station", "rail", (397,511), "#b9ccb3", "#f6bc66"),
    ("privacy", "camera", "shield", "recording", (366,302), "#e15c4e", "#8da5a3"),
)

def pixel(video, seconds, point):
    raw=subprocess.check_output(["ffmpeg","-v","error","-ss",str(seconds),"-i",str(video),
        "-frames:v","1","-c:v","png","-threads","1","-f","image2pipe","-"],timeout=20)
    im=Image.open(io.BytesIO(raw)).convert("RGB")
    return im.getpixel((round(point[0]*im.width/540),round(point[1]*im.height/960)))

def distance(rgb, color):
    expected=tuple(int(color[i:i+2],16) for i in (1,3,5))
    return sum(abs(a-b) for a,b in zip(rgb,expected))

class MechanismTests(unittest.TestCase):
    def test_director_contract(self):
        for _,subject,target,mechanism,*_ in CASES:
            old={"intent":"cause_effect","subject":subject,"target":target}
            plan={**old,"mechanism":mechanism}
            self.assertEqual(validate_explainer(plan),plan)
            self.assertNotEqual(identity(plan),identity(old))
            for bad in ({**plan,"intent":"interaction"},{**plan,"mechanism":[]},
                        {**plan,"mechanism":"unknown"},{**plan,"action":"inspect"}):
                with self.assertRaises(ValueError):
                    validate_explainer(bad)
        with self.assertRaises(ValueError):
            validate_explainer({"intent":"cause_effect","subject":"battery","target":"station","mechanism":"power"})

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_encoded_state_cross_topic(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for topic,subject,target,mechanism,point,early,late in CASES:
                with self.subTest(topic=topic):
                    baseline={"intent":"cause_effect","subject":subject,"target":target}
                    states=[]; motion=[]
                    for label,plan in (("before",baseline),("after",{**baseline,"mechanism":mechanism})):
                        intermediate=root/f"{topic}-{label}-raw.mp4"
                        video=root/f"{topic}-{label}.mp4"
                        self.assertEqual(render_explainer(plan,intermediate,(360,640),4.5),135)
                        subprocess.run(["ffmpeg","-y","-v","error","-i",str(intermediate),
                            "-f","lavfi","-i","sine=frequency=440:duration=4.5","-vf",
                            "drawbox=y=ih-90:w=iw:h=90:color=black@0.7:t=fill",
                            "-c:v","libx264","-threads","2","-c:a","aac","-shortest",str(video)],
                            check=True,timeout=30)
                        subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(video),"-f","null","-"],
                            check=True,timeout=30)
                        colors=(pixel(video,.5,point),pixel(video,3.8,point))
                        states.append(distance(colors[0],early)<65 and distance(colors[1],late)<65)
                        report=sample_shot(video,0,4.5)
                        self.assertEqual(report["status"],"sampled")
                        motion.append(report["candidate_seconds"])
                        print(topic,label,"state pixels",colors,"candidate seconds",motion[-1],flush=True)
                    # The desired process state is absent from the legacy metaphor
                    # but visible in the new decoded clip. No motion-score inflation.
                    self.assertEqual(states,[False,True])

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg required")
    def test_recording_door_sweeps_lens_before_release(self):
        plan = dict(intent="cause_effect", subject="camera", target="shield", mechanism="recording")
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "recording.mp4"
            render_explainer(plan, video, (360, 640), 5.7)
            # Read the track above the fingertip. A moving LED alone cannot
            # pass this test. The panel moves right to left and stays closed.
            for seconds, expected in ((.5, (False, False, True)),
                                      (2.5, (False, True, True)),
                                      (3.6, (True, True, False)),
                                      (5.5, (True, True, False))):
                with self.subTest(seconds=seconds):
                    panel = tuple(distance(pixel(video, seconds, (x, 385)), "#efbe84") < 65
                                  for x in (120, 240))
                    led = distance(pixel(video, seconds, (366, 302)), "#e15c4e") < 65
                    self.assertEqual((*panel, led), expected)

    def test_recording_control_requires_explicit_camera_pair(self):
        for subject, target in (("battery", "chip"), ("volcano", "lava"),
                                ("train", "station"), ("coin", "wallet")):
            with self.subTest(subject=subject), self.assertRaises(ValueError):
                validate_explainer(dict(intent="cause_effect", subject=subject,
                                        target=target, mechanism="recording"))
