"""Matched rendered spatial action fixtures, with independent decoded state checks."""
import io
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from creator_studio.hybrid import validate_explainer, render_explainer, identity
from creator_studio.frame_motion import sample_shot

CASES=(
    ("technology","person","map","street",(205,129,85),(0,430,540,550)),
    ("science","volcano","lava","volcanic_landscape",(237,138,77),(275,565,445,685)),
    ("travel","train","station","platform",(232,178,113),(0,580,540,597)),
)

def frame(video,seconds):
    raw=subprocess.check_output(["ffmpeg","-v","error","-ss",str(seconds),"-i",str(video),"-frames:v","1",
                                 "-c:v","png","-threads","1","-f","image2pipe","-"],timeout=20)
    return Image.open(io.BytesIO(raw)).convert("RGB")

def mask(im, color, region):
    x0,y0,x1,y1=region
    # Independent RGB evidence in a fixed output-space region, not renderer state.
    roi=im.crop((round(x0*im.width/540),round(y0*im.height/960),
                 round(x1*im.width/540),round(y1*im.height/960)))
    xs=[]
    for y in range(roi.height):
        for x in range(roi.width):
            if sum(abs(a-b) for a,b in zip(roi.getpixel((x,y)),color))<38:
                xs.append(x)
    return len(xs),round(sum(xs)/len(xs)*540/im.width+x0,1) if xs else None

class SpatialEnvironmentTests(unittest.TestCase):
    def test_contract(self):
        for _,subject,target,mode,*_ in CASES:
            before={"intent":"spatial","subject":subject,"target":target}
            after={**before,"environment":mode}
            self.assertEqual(validate_explainer(before),before)
            self.assertEqual(validate_explainer(after),after)
            self.assertNotEqual(identity(before),identity(after))
            for bad in ({**after,"environment":"unknown"},{**after,"environment":[]},
                        {**after,"intent":"interaction"},{**after,"action":"compare"}):
                with self.assertRaises(ValueError):
                    validate_explainer(bad)
        with self.assertRaises(ValueError):
            validate_explainer({"intent":"spatial","subject":"person","target":"map","environment":"platform"})

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_rendered_subject_progression(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for topic,subject,target,mode,color,region in CASES:
                with self.subTest(topic=topic):
                    before={"intent":"spatial","subject":subject,"target":target}
                    measurements=[]
                    for label,plan in (("before",before),("after",{**before,"environment":mode})):
                        raw=root/f"{topic}-{label}-raw.mp4"; video=root/f"{topic}-{label}.mp4"
                        self.assertEqual(render_explainer(plan,raw,(360,640),4.5),135)
                        subprocess.run(["ffmpeg","-v","error","-y","-i",str(raw),"-f","lavfi","-i",
                            "sine=frequency=440:duration=4.5","-vf","drawbox=y=ih-90:w=iw:h=90:color=black@0.7:t=fill",
                            "-c:v","libx264","-threads","2","-c:a","aac","-shortest",str(video)],check=True,timeout=30)
                        subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(video),"-f","null","-"],check=True,timeout=30)
                        early,late=(mask(frame(video,s),color,region) for s in (.5,3.8))
                        motion=sample_shot(video,0,4.5)
                        self.assertEqual(motion["status"],"sampled")
                        measurements.append((early,late))
                        print(topic,label,early,late,"decoded motion",motion["candidate_seconds"],flush=True)
                    def progression(result):
                        (n0,x0),(n1,x1)=result
                        if mode=="volcanic_landscape":
                            return n0<20 and n1>100
                        return n0>100 and n1>100 and x0 is not None and x1 is not None and x1-x0>100
                    self.assertEqual([progression(m) for m in measurements],[False,True])
