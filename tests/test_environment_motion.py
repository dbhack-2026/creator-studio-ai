import copy
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw,ImageChops
from creator_studio.environment_motion import EnvironmentLayer,validate_effect
from creator_studio.layered_motion import validate,render
from creator_studio.visual_asset import stage
from creator_studio.engine import run
from creator_studio.clips import _input

EFFECT={"kind":"advected_water","polygon":[[.2,.25],[.8,.25],[.8,.6],[.2,.6]],
        "direction":[1,.1],"speed":1.2,"strength":1}

class EnvironmentTests(unittest.TestCase):
    def test_masked_time_varying_original_texture(self):
        base=Image.new("RGB",(360,640),(12,25,35));draw=ImageDraw.Draw(base)
        draw.rectangle((72,160,288,384),fill=(15,100,130))
        for x in range(80,280,9): draw.line((x,170,x+9,375),fill=(90,220,225),width=3)
        layer=EnvironmentLayer(base,EFFECT)
        a,b=base.copy(),base.copy()
        layer.apply(a,.2);layer.apply(b,.9)
        self.assertIsNone(ImageChops.difference(a.crop((0,0,360,140)),base.crop((0,0,360,140))).getbbox())
        self.assertIsNotNone(ImageChops.difference(a.crop((80,170,280,375)),b.crop((80,170,280,375))).getbbox())
        self.assertEqual(validate_effect(EFFECT),validate_effect(validate_effect(EFFECT)))
        for changed in ({"speed":30},{"strength":False},{"kind":"arbitrary"},{"direction":[0,0]}):
            with self.assertRaises(ValueError): validate_effect({**EFFECT,**changed})

    def test_environment_is_rendered_with_actor_and_camera_path(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_VISUAL_ROOT":str(Path(d)/"assets")}):
            root=Path(d);plate=Image.new("RGB",(360,640),(35,70,80))
            draw=ImageDraw.Draw(plate)
            for x in range(78,285,8): draw.line((x,160,x+3,370),fill=(110,180,195),width=3)
            actor=plate.copy();ImageDraw.Draw(actor).rectangle((30,120,100,180),fill=(230,20,15))
            def put(im):
                b=io.BytesIO();im.save(b,format="PNG");return stage(b.getvalue())
            p,s=put(plate),put(actor)
            base=root/"base.png";plate.save(base)
            motion={"effect":"layered_scene","source":s,"detail_source":p,"actors":[{
                "polygon":[[.085,.19],[.275,.19],[.275,.28],[.085,.28]],
                "path":[{"at":0,"center":[.2,.23],"scale":1},{"at":1,"center":[.8,.23],"scale":1}],
                "grounding":{"shadow":.8,"reflection":.5}}],
                "wide":{"focus":[.5,.5],"zoom":1,"end_focus":[.53,.5],"end_zoom":1.12},
                "detail":{"focus":[.5,.5],"zoom":1},"cut_fraction":.5,"flow":None,
                "environment":{"wide":[],"detail":[EFFECT]}}
            self.assertEqual(validate(motion),validate(validate(motion)))
            bad=copy.deepcopy(motion);bad["actors"][0]["grounding"]["shadow"]=2
            with self.assertRaises(ValueError): validate(bad)
            bad=copy.deepcopy(motion);bad["environment"]["detail"]=[EFFECT]*4
            with self.assertRaises(ValueError): validate(bad)
            plan={"schema_version":1,"title":"Environment test","format":"vertical","tts":"espeak","stock":False,"scenes":[
                {"scene_id":"water","narration":"Water moves through pipes.","subject":"water pipe","action":"flowing","setting":"city",
                 "media_strategy":"provided_image","visual_asset":{**p,"motion":motion}}]}
            different=copy.deepcopy(plan);different["scenes"][0]["visual_asset"]["motion"]["environment"]["detail"][0]["speed"]=.6
            self.assertNotEqual(_input(plan,"water",360)[1],_input(different,"water",360)[1])
            path=root/"video.mp4";receipt=render(base,path,(360,640),2.4,motion)
            self.assertEqual(receipt["grounded_actor_count"],1)
            self.assertEqual(receipt["environment_effects"]["detail"],["advected_water"])
            self.assertFalse(receipt["physical_simulation"])
            def frame(t):
                out=root/"f.png";run(["ffmpeg","-y","-v","error","-ss",str(t),"-i",str(path),"-frames:v","1","-threads","1",str(out)])
                with Image.open(out) as im: return im.copy()
            a,b=frame(1.4),frame(2.1)
            self.assertIsNotNone(ImageChops.difference(a.crop((80,170,280,360)),b.crop((80,170,280,360))).getbbox())
            run(["ffmpeg","-v","error","-xerror","-i",str(path),"-f","null","-"])
