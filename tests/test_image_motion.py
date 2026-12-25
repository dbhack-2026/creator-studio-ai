"""Directed image motion is rendered by the real clip engine, not labels."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from PIL import Image, ImageDraw, ImageChops
from creator_studio.image_motion import render, validate_motion
from creator_studio.engine import run

MOTION={"effect":"directional_flow","polygon":[[.2,.3],[.8,.3],[.8,.58],[.2,.58]],
        "direction":[1,0],"focus":[.5,.44],"zoom":1.8,"cut_fraction":.4}


class ImageMotionTests(unittest.TestCase):
    def test_validation(self):
        self.assertEqual(validate_motion(validate_motion(MOTION)),validate_motion(MOTION))
        for key,value in [("direction",[0,0]),("zoom",9),("polygon",[[0,0],[1,1],[0,1],[1,0]]),
                          ("cut_fraction",1),("focus",[4,.2])]:
            with self.assertRaises(ValueError):
                validate_motion({**MOTION,key:value})
    def test_actual_encoded_cut_and_motion(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            im=Image.new("RGB",(360,640),(40,70,100))
            draw=ImageDraw.Draw(im)
            draw.rectangle((72,192,288,371),fill=(20,125,135))
            for x in range(90,280,12):
                draw.line((x,205,x+4,357),fill=(120,200,210),width=2)
            source=root/"source.png"; im.save(source)
            output=root/"motion.mp4"
            evidence=render(source,output,(360,640),2.4,MOTION)
            self.assertEqual(evidence["method"],"masked_texture_and_directed_particles")
            self.assertFalse(evidence["physical_simulation"])
            self.assertAlmostEqual(evidence["cut_seconds"],.96,delta=.06)
            frames=[]
            for i,t in enumerate([.2,.7,1.2,2.0]):
                f=root/f"frame{i}.png"
                run(["ffmpeg","-v","error","-ss",str(t),"-i",str(output),"-frames:v","1","-threads","1",str(f)])
                with Image.open(f) as data: frames.append(data.convert("RGB"))
            self.assertEqual(frames[0].size,(360,640))
            # Center close shot enlarges the colored structure.
            a=frames[0].getpixel((30,320));b=frames[2].getpixel((30,320))
            self.assertGreater(sum(abs(x-y) for x,y in zip(a,b)),30)
            self.assertIsNotNone(ImageChops.difference(frames[2],frames[3]).getbbox())
            run(["ffmpeg","-v","error","-xerror","-i",str(output),"-f","null","-"])


if __name__=="__main__":
    unittest.main()
