import copy
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw
from creator_studio.foreground_occlusion import Foreground, validate_regions
from creator_studio.layered_motion import validate, render
from creator_studio.visual_asset import stage
from creator_studio.engine import run
from creator_studio.clips import _input


class ForegroundOcclusionTests(unittest.TestCase):
    def test_concave_and_validation(self):
        shape={"id":"rail","polygon":[[.1,.1],[.6,.1],[.6,.2],[.3,.2],[.3,.4],[.1,.4]]}
        self.assertEqual(validate_regions(validate_regions([shape])),validate_regions([shape]))
        for p in ([[.1,.1],[.5,.5],[.1,.5],[.5,.1]],
                  [[.1,.1],[.3,.1],[.3,.3],[.1,.1]],
                  [[0,0],[1,0],[1,1],[0,1]],
                  [[.1,.1],[.4,.1],[.2,.1],[.4,.4],[.1,.4]]):
            with self.assertRaises(ValueError):validate_regions([{"id":"bad","polygon":p}])
        with self.assertRaises(ValueError):validate_regions([shape,shape])

    def test_core_restoration_with_transparent_surroundings(self):
        base=Image.new("RGB",(200,300),(80,120,90))
        ImageDraw.Draw(base).rectangle((80,40,102,230),fill=(190,130,40))
        fg=Foreground(base,[{"id":"post","polygon":[[.4,.1334],[.51,.1334],[.51,.7666],[.4,.7666]]}])
        changed=Image.new("RGB",base.size,(220,40,40))
        fg.apply(changed,sample_frame=12)
        self.assertEqual(changed.getpixel((90,150)),base.getpixel((90,150)))
        self.assertEqual(changed.getpixel((120,150)),(220,40,40))
        self.assertGreater(fg.receipt()["samples"][0]["changed_core_pixels_before"],0)
        self.assertEqual(fg.receipt()["samples"][0]["changed_core_pixels_after"],0)

    def test_environment_does_not_sample_foreground_colors(self):
        from creator_studio.environment_motion import EnvironmentLayer
        base=Image.new("RGB",(360,640),(22,95,115))
        d=ImageDraw.Draw(base)
        for x in range(75,290,7):d.line((x,165,x+5,380),fill=(75,190,201),width=3)
        d.rectangle((168,160,192,384),fill=(235,25,20))
        fg=Foreground(base,[{"id":"post","polygon":[[168/360,.25],[193/360,.25],[193/360,.6015],[168/360,.6015]]}])
        effect={"kind":"advected_water","polygon":[[.2,.25],[.8,.25],[.8,.60],[.2,.60]],"direction":[1,0],"speed":1,"strength":1}
        normal=EnvironmentLayer(base,effect)
        guarded=EnvironmentLayer(base,effect,exclusion=fg.exclusion())
        # The transported source texture has neutral values at the occluder
        # instead of red/high-contrast foreground material.
        x=180-guarded.bounds[0];y=300-guarded.bounds[1]
        self.assertEqual(guarded.texture.getpixel((x,y)),(128,128,128))
        a,b=base.copy(),base.copy()
        normal.apply(a,.6);guarded.apply(b,.6)
        self.assertEqual(b.getpixel((180,300)),base.getpixel((180,300)))
        self.assertNotEqual(a.getpixel((180,300)),base.getpixel((180,300)))
        from PIL import ImageChops
        self.assertIsNotNone(ImageChops.difference(b.crop((78,200,118,330)),base.crop((78,200,118,330))).getbbox())

    def test_decoded_actor_passes_behind_rail_and_identity_changes(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_VISUAL_ROOT":str(Path(d)/"assets")}):
            root=Path(d);base=Image.new("RGB",(360,640),(22,68,50))
            ImageDraw.Draw(base).rectangle((168,180,192,460),fill=(205,190,160))
            source=Image.new("RGB",base.size,(22,68,50))
            ImageDraw.Draw(source).rectangle((30,275,130,365),fill=(220,25,20))
            def bind(im):
                data=io.BytesIO();im.save(data,format="PNG");return stage(data.getvalue())
            b,s=bind(base),bind(source)
            base_path=root/"base.png";base.save(base_path)
            motion={"effect":"layered_scene","source":s,"detail_source":None,
                    "actors":[{"polygon":[[30/360,275/640],[130/360,275/640],[130/360,365/640],[30/360,365/640]],
                    "path":[{"at":0,"center":[.2,.5],"scale":1},{"at":1,"center":[.8,.5],"scale":1}]}],
                    "wide":{"focus":[.5,.5],"zoom":1,"end_zoom":1},"detail":{"focus":[.5,.5],"zoom":1},
                    "cut_fraction":.5,"flow":None,"single_shot":True,
                    "foreground":{"wide":[{"id":"rail","polygon":[[168/360,180/640],[193/360,180/640],[193/360,461/640],[168/360,461/640]]}],"detail":[]}}
            self.assertEqual(validate(motion),validate(validate(motion)))
            plan={"schema_version":1,"title":"Foreground","format":"vertical","tts":"espeak","stock":False,"scenes":[
                {"scene_id":"actor","narration":"The moving object passes behind the rail.","subject":"object","action":"moving","setting":"workshop",
                 "media_strategy":"provided_image","visual_asset":{**b,"motion":motion}}]}
            bare=copy.deepcopy(plan);bare["scenes"][0]["visual_asset"]["motion"].pop("foreground")
            self.assertNotEqual(_input(plan,"actor",360)[1],_input(bare,"actor",360)[1])
            video=root/"occluded.mp4";receipt=render(base_path,video,(360,640),2.4,motion)
            self.assertFalse(receipt["foreground_texture_guard"])
            evidence=receipt["foreground_occlusion"]["wide"]
            self.assertTrue(evidence["overlap_observed"])
            self.assertEqual(len(evidence["samples"]),3)
            self.assertTrue(all(s["changed_core_pixels_after"]==0 for s in evidence["samples"]))
            frame=root/"frame.png"
            run(["ffmpeg","-v","error","-ss","1.18","-i",str(video),"-frames:v","1","-threads","1",str(frame)])
            with Image.open(frame) as image:
                # A continuous actor is visible on both sides, but not over the post.
                for x in (145,210):
                    r,g,b=image.getpixel((x,320));self.assertGreater(r,g+100)
                r,g,b=image.getpixel((180,320));self.assertLess(abs(r-g),40);self.assertGreater(g,150)
