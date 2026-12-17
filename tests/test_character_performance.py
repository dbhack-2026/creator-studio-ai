"""Rendered actor performance controls; no reliance on declared motion or metadata."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from creator_studio.hybrid import validate_explainer, render_explainer, identity
from creator_studio.frame_motion import sample_shot
from test_spatial_environments import frame

CASES=(
    ("technology","glasses","map","fit",(81,60,96),(170,315,305,365)),
    ("science","volcano","lava","observe",(147,100,79),(235,300,318,403)),
    ("travel","map","train","consult",(169,225,199),(130,465,305,680)),
)

# Rock has two distinct faces. Test the actual transfer between the tray
# and upper hand after the lift completes, not a transitional single pixel
# count (which is sensitive to codec/Pillow version, pose and antialiasing).
ROCK_COLORS=((93,87,84),(147,100,79))
TRAY=(411,540,479,594)
HAND=(235,325,315,415)

def specimen_state(im):
    return tuple(tuple(mask(im,color,region)[0] for color in ROCK_COLORS)
                 for region in (TRAY,HAND))

def specimen_progress(early,late):
    tray_early,hand_early=early
    tray_late,hand_late=late
    # Both faces must leave the tray and appear in the hand. A static,
    # absent, duplicated or reverse-motion specimen cannot pass.
    return (all(v>=100 for v in tray_early+hand_late) and
            all(v<40 for v in hand_early+tray_late))

def mask(im,color,region):
    x0,y0,x1,y1=region
    roi=im.crop((round(x0*im.width/540),round(y0*im.height/960),
                 round(x1*im.width/540),round(y1*im.height/960)))
    ys=[]
    for y in range(roi.height):
        for x in range(roi.width):
            if sum(abs(a-b) for a,b in zip(roi.getpixel((x,y)),color))<34:
                ys.append(y)
    return len(ys),round(y0+sum(ys)/len(ys)*960/im.height,1) if ys else None

class CharacterPerformanceTests(unittest.TestCase):
    def test_contract(self):
        for _,subject,target,action,*_ in CASES:
            baseline={"intent":"interaction","subject":subject,"target":target,"action":"inspect"}
            plan={**baseline,"action":action}
            self.assertEqual(validate_explainer(plan),plan)
            self.assertNotEqual(identity(baseline),identity(plan))
            for bad in ({**plan,"intent":"spatial"},{**plan,"target":"battery"},
                        {**plan,"action":[]},{**plan,"environment":"street"}):
                with self.assertRaises(ValueError):
                    validate_explainer(bad)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_encoded_action_progression(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for topic,subject,target,action,color,region in CASES:
                with self.subTest(topic=topic):
                    before={"intent":"interaction","subject":subject,"target":target,"action":"inspect"}
                    states=[]
                    for label,plan in (("before",before),("after",{**before,"action":action})):
                        raw=root/f"{topic}-{label}-raw.mp4";video=root/f"{topic}-{label}.mp4"
                        self.assertEqual(render_explainer(plan,raw,(360,640),4.5),135)
                        subprocess.run(["ffmpeg","-v","error","-y","-i",str(raw),"-f","lavfi","-i",
                            "sine=frequency=440:duration=4.5","-vf","drawbox=y=ih-90:w=iw:h=90:color=black@0.7:t=fill",
                            "-c:v","libx264","-threads","2","-c:a","aac","-shortest",str(video)],check=True,timeout=30)
                        subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(video),"-f","null","-"],check=True,timeout=30)
                        if action=="observe":
                            early,late=(specimen_state(frame(video,s)) for s in (.25,4.1))
                            self.assertFalse(specimen_progress(early,early))
                            self.assertFalse(specimen_progress(late,late))
                            self.assertFalse(specimen_progress(late,early))
                            self.assertFalse(specimen_progress(early,(early[0],late[1])))
                            self.assertFalse(specimen_progress((late[0],early[1]),late))
                        else:
                            early,late=(mask(frame(video,s),color,region) for s in (.25,3.3))
                        motion=sample_shot(video,0,4.5)
                        self.assertEqual(motion["status"],"sampled")
                        states.append((early,late))
                        print(topic,label,early,late,"decoded motion",motion["candidate_seconds"],flush=True)
                    def progressed(result):
                        if action=="observe":
                            return specimen_progress(*result)
                        (n0,y0),(n1,y1)=result
                        if action=="consult":
                            return n0>100 and n1>100 and y0-y1>50
                        return n1-n0>100
                    self.assertEqual([progressed(v) for v in states],[False,True])
