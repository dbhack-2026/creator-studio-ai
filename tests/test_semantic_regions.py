import base64
import copy
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw
from creator_studio.semantic_regions import prepare, bind, validate
from creator_studio.visual_asset import stage, validate_asset
from creator_studio.scene_direction import compile
from creator_studio.engine import validate as validate_plan
from creator_studio.layered_motion import render

class SemanticRegionsTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        env=patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_VISUAL_ROOT":str(self.root/"assets")})
        env.start();self.addCleanup(env.stop)
        im=Image.new("RGB",(360,640),(20,60,90))
        draw=ImageDraw.Draw(im)
        for x in range(50,300,9):draw.line((x,190,x+10,370),fill=(40,160,180),width=3)
        draw.rectangle((171,160,190,420),fill=(215,170,100))
        self.plate=self.root/"plate.png";im.save(self.plate)
        self.asset=stage(self.plate.read_bytes())
        self.report={"version":1,"scene_id":"flow","source_sha256":self.asset["sha256"],"origin":"chatgpt_vision","regions":[
            {"id":"fluid","label":"water","role":"moving_material","polygon":[[.15,.3],[.85,.3],[.85,.58],[.15,.58]],"effect":{"kind":"advected_water","direction":[1,0],"speed":1,"strength":.7}},
            {"id":"post","label":"metal support","role":"opaque_foreground","polygon":[[.475,.25],[.53,.25],[.53,.66],[.475,.66]]},
            {"id":"glass","label":"clear glass","role":"transparent_material","box":[.1,.2,.9,.7]},
            {"id":"unknown","label":"uncertain shadow","role":"uncertain","box":[.3,.7,.4,.8]}]}
        self.direction={"version":1,"title":"Flow","format":"vertical","style":"Documentary","scenes":[dict(scene_id="flow",narration="Water moves.",subject="Water pipe",action="flows",setting="factory",intent="process",visual_beat="Flow inside pipe",motion_intent="Water moves behind the post",seconds=2)]}

    def test_request_and_compile(self):
        r=prepare(self.asset,"flow","Localized flow")
        self.assertEqual(r["source_sha256"],self.asset["sha256"])
        self.assertEqual(Image.open(io.BytesIO(base64.b64decode(r["image_jpeg_base64"]))).size,(360,640))
        plan=compile(self.direction,[{"scene_id":"flow","visual_asset":self.asset,"semantic_map":self.report}])
        self.assertEqual(validate_plan(plan),plan)
        motion=plan["scenes"][0]["visual_asset"]["motion"]
        self.assertEqual(len(motion["foreground"]["wide"]),1)
        self.assertEqual(len(motion["environment"]["wide"]),1)
        self.assertEqual(motion["semantic_map"],validate(self.report))
        plan["scenes"][0]["scene_id"]="different"
        with self.assertRaises(ValueError):validate_plan(plan)

    def test_fail_closed(self):
        for change in (
            lambda r:r.update(source_sha256="0"*64),
            lambda r:r.update(scene_id="wrong"),
            lambda r:r["regions"][2].update(effect={"kind":"advected_water"}),
            lambda r:r["regions"][0]["effect"].update(kind="physics"),
            lambda r:r["regions"][1].update(id="fluid"),
            lambda r:r["regions"][2].update(box=[.9,.1,.2,.3]),
            lambda r:r.update(origin="automatic_detector"),
            lambda r:r["regions"].pop(0),
        ):
            report=copy.deepcopy(self.report);change(report)
            with self.assertRaises(ValueError):bind(self.asset,"flow",report)
        asset=bind(self.asset,"flow",self.report)
        with self.assertRaises(ValueError):bind(asset,"flow",self.report)
        bad=copy.deepcopy(asset);bad["motion"]["environment"]["wide"][0]["strength"]=.9
        with self.assertRaises(ValueError):validate_asset(bad)
        bad=copy.deepcopy(asset);bad["sha256"]="0"*64;bad["file"]="0"*64+".png"
        with self.assertRaises(ValueError):validate_asset(bad)
        with patch.dict(os.environ,{"CREATOR_CLOUD":"1"}):
            with self.assertRaises(ValueError):prepare(self.asset,"flow","Flow")

    def test_actual_render_and_receipt(self):
        asset=bind(self.asset,"flow",self.report)
        result=render(self.plate,self.root/"clip.mp4",(360,640),1.5,asset["motion"])
        self.assertTrue((self.root/"clip.mp4").stat().st_size>1000)
        self.assertTrue(result["foreground_texture_guard"])
        receipt=result["semantic_region_analysis"]
        self.assertFalse(receipt["semantic_verified"])
        self.assertEqual(len(receipt["regions"]),4)
        self.assertEqual(receipt["source_sha256"],self.asset["sha256"])
