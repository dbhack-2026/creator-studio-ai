import copy
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from creator_studio.visual_asset import stage
from creator_studio.layered_motion import render, validate
from creator_studio.state_motion import StateLayer
from creator_studio.engine import run
from creator_studio.clips import _input

class StateMotionTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        env=patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_VISUAL_ROOT":str(self.root/"assets")})
        env.start();self.addCleanup(env.stop)
        self.base=Image.new("RGB",(360,640),(20,30,40))
        self.target=Image.new("RGB",(360,640),(215,50,25))
        def put(im):
            data=io.BytesIO();im.save(data,format="PNG");return stage(data.getvalue())
        self.base_ref=put(self.base);self.target_ref=put(self.target)
        self.path=self.root/"base.png";self.base.save(self.path)
        self.track={"source":self.target_ref,"polygon":[[.25,.25],[.75,.25],[.75,.75],[.25,.75]],"start":.2,"end":.8,"reveal":"up"}
        self.motion={"effect":"layered_scene","source":self.base_ref,"detail_source":None,"actors":[],"wide":{"focus":[.5,.5],"zoom":1,"end_zoom":1},"detail":{"focus":[.5,.5],"zoom":1},"cut_fraction":.5,"flow":None,"single_shot":True,"state_tracks":[self.track]}

    def test_directional_progress_and_unchanged_outside(self):
        for direction, lit, unlit in [("up",(180,420),(180,220)),("down",(180,220),(180,420)),("left",(225,320),(135,320)),("right",(135,320),(225,320))]:
            layer=StateLayer(self.base,self.target,{**self.track,"reveal":direction})
            for t in (0,.2,.5,.8,1):
                plate=self.base.copy()
                layer.apply(plate,t,t)
                self.assertEqual(plate.getpixel((30,30)),self.base.getpixel((30,30)))
                if t<=.2: self.assertEqual(plate.tobytes(),self.base.tobytes())
                elif t==.5:
                    self.assertEqual(plate.getpixel(lit),self.target.getpixel(lit))
                    self.assertEqual(plate.getpixel(unlit),self.base.getpixel(unlit))
                else: self.assertEqual(plate.getpixel((180,320)),self.target.getpixel((180,320)))
        with self.assertRaises(ValueError):
            StateLayer(self.base,Image.new("RGB",(640,360)),self.track)
        with self.assertRaisesRegex(ValueError,"no meaningful local pixel difference"):
            StateLayer(self.base,self.base,self.track)

    def test_validation_and_input_identity(self):
        self.assertEqual(validate(validate(self.motion)),validate(self.motion))
        for mutate in (
            lambda m:m.pop("single_shot"),
            lambda m:m["state_tracks"][0].update(end=.21),
            lambda m:m["state_tracks"][0].update(reveal="unknown"),
            lambda m:m["state_tracks"][0].update(polygon=[[.1,.1],[.9,.9],[.1,.9],[.9,.1]]),
            lambda m:m["state_tracks"][0]["source"].update(file="../bad.png"),
            lambda m:m["state_tracks"][0].update(texture={"kind":"advected_water","direction":[0,0],"speed":1,"strength":1}),
        ):
            bad=copy.deepcopy(self.motion);mutate(bad)
            with self.assertRaises(ValueError):validate(bad)
        plan={"schema_version":1,"title":"Action","format":"vertical","tts":"espeak","stock":False,
              "scenes":[{"scene_id":"a","narration":"The state changes.","subject":"material","action":"changing","setting":"workshop",
                         "media_strategy":"provided_image","visual_asset":{**self.base_ref,"motion":self.motion}}]}
        changed=copy.deepcopy(plan);changed["scenes"][0]["visual_asset"]["motion"]["state_tracks"][0]["end"]=.9
        self.assertNotEqual(_input(plan,"a",360)[1],_input(changed,"a",360)[1])

    def test_decoded_real_progress_and_tamper_failure(self):
        out=self.root/"state.mp4"
        receipt=render(self.path,out,(360,640),2.4,self.motion)
        self.assertEqual(receipt["state_track_count"],1)
        self.assertEqual(receipt["state_tracks"][0]["source_sha256"],self.target_ref["sha256"])
        self.assertIsNone(receipt["cut_seconds"])
        def frame(t):
            f=self.root/"frame.png"
            run(["ffmpeg","-v","error","-y","-ss",str(t),"-i",str(out),"-frames:v","1","-threads","1",str(f)])
            with Image.open(f) as im:return im.copy()
        early,mid,last=frame(.15),frame(1.2),frame(2.1)
        self.assertLess(early.getpixel((180,420))[0],50)
        self.assertGreater(mid.getpixel((180,420))[0],180)
        self.assertLess(mid.getpixel((180,220))[0],50)
        self.assertGreater(last.getpixel((180,220))[0],180)
        self.assertLess(last.getpixel((30,30))[0],50)
        (self.root/"assets"/self.target_ref["file"]).write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError,"SHA-256"):
            render(self.path,self.root/"bad.mp4",(360,640),2.4,self.motion)
        self.assertFalse((self.root/"bad.mp4").exists())
