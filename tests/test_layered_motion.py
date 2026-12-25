import copy
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw
from creator_studio.visual_asset import stage, validate_asset
from creator_studio.layered_motion import render, validate, pose
from creator_studio.engine import run
from creator_studio.clips import _input
from creator_studio.production import produce_plan

class LayeredMotionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.env=patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_VISUAL_ROOT":str(self.root/"assets")})
        self.env.start();self.addCleanup(self.env.stop)
        base=Image.new("RGB",(360,640),(25,45,70))
        source=base.copy();ImageDraw.Draw(source).rectangle((30,120,100,180),fill=(240,10,20))
        detail=Image.new("RGB",(360,640),(10,150,100))
        def put(im):
            b=io.BytesIO();im.save(b,format="PNG");return stage(b.getvalue())
        self.base=put(base);self.source=put(source);self.detail=put(detail)
        self.path=self.root/"background.png";base.save(self.path)
        self.motion={"effect":"layered_scene","source":self.source,"detail_source":self.detail,
                     "actors":[{"polygon":[[.085,.19],[.275,.19],[.275,.28],[.085,.28]],"path":[
                         {"at":0,"center":[.2,.23],"scale":1},{"at":1,"center":[.8,.23],"scale":1}]}],
                     "wide":{"focus":[.5,.5],"zoom":1},"detail":{"focus":[.5,.5],"zoom":1},
                     "cut_fraction":.5,"flow":None}

    def test_direction_contract_and_fail_closed(self):
        self.assertEqual(validate(validate(self.motion)),validate(self.motion))
        self.assertEqual(pose(self.motion["actors"][0]["path"],.5),([.5,.23],1))
        bad=copy.deepcopy(self.motion);bad["source"]["motion"]=self.motion
        with self.assertRaises(ValueError): validate(bad)
        bad=copy.deepcopy(self.motion);bad["actors"][0]["path"][1]["at"]=.4
        with self.assertRaises(ValueError): validate(bad)
        bad=copy.deepcopy(self.motion);bad["detail_source"]["file"]="../bad.png"
        with self.assertRaises(ValueError): validate(bad)
        (self.root/"assets"/self.source["file"]).write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError,"SHA-256"):
            render(self.path,self.root/"bad.mp4",(360,640),2,self.motion)

    def test_decoded_independent_actor_and_new_plate(self):
        path=self.root/"motion.mp4"
        evidence=render(self.path,path,(360,640),2.4,self.motion)
        self.assertEqual(evidence["actor_count"],1)
        self.assertEqual(evidence["detail_source_sha256"],self.detail["sha256"])
        def sample(t):
            f=self.root/"sample.png"
            run(["ffmpeg","-y","-v","error","-ss",str(t),"-i",str(path),"-frames:v","1","-threads","1",str(f)])
            with Image.open(f) as im:
                return im.copy()
        a,b,c=sample(.05),sample(.95),sample(1.8)
        self.assertGreater(a.getpixel((72,147))[0],150)
        self.assertGreater(b.getpixel((255,147))[0],150)
        self.assertLess(b.getpixel((72,147))[0],80)
        self.assertGreater(c.getpixel((180,300))[1],100)

    def test_integrated_clip_with_layer_source_identity(self):
        plan={"schema_version":1,"format":"vertical","title":"Actor proof","tts":"espeak","stock":False,
              "production_profile":"editorial_v1","scenes":[{"scene_id":"traffic","narration":"Traffic moves.",
                "subject":"traffic","action":"moving","setting":"street","media_strategy":"provided_image",
                "visual_asset":{**self.base,"motion":self.motion}}]}
        changed=copy.deepcopy(plan);changed["scenes"][0]["visual_asset"]["motion"]["actors"][0]["path"][1]["center"]=[.7,.23]
        self.assertNotEqual(_input(plan,"traffic",360)[1],_input(changed,"traffic",360)[1])
        def speech(text,path,*args,**kwargs):
            run(["ffmpeg","-v","error","-y","-f","lavfi","-i","sine=frequency=500:duration=2.4","-ar","24000",str(path)])
            return []
        with patch("creator_studio.engine.speak",side_effect=speech):
            r=produce_plan(plan,self.root/"production",360)
        self.assertEqual(r["status"],"preview_ready")
        s=r["preview"]["clips"][0]["visual_source"]
        self.assertEqual(s["composition_method"],"provided_image_layered_motion")
        self.assertEqual(s["provided_visual"]["motion"]["actor_count"],1)
        self.assertFalse(r["editorially_verified"])
