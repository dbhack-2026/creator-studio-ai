import copy
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageChops,ImageDraw
from creator_studio.boundary_refinement import refine,validate,METHOD
from creator_studio.foreground_occlusion import Foreground
from creator_studio.visual_asset import stage
from creator_studio.clips import _input
from creator_studio.layered_motion import render

def iou(a,b):
    a=a.point(lambda v:255 if v>=128 else 0);b=b.point(lambda v:255 if v>=128 else 0)
    return ImageChops.multiply(a,b).histogram()[255]/ImageChops.lighter(a,b).histogram()[255]

class BoundaryRefinementTests(unittest.TestCase):
    def test_coarse_seed_converges_to_image_boundary(self):
        base=Image.new("RGB",(180,160),(28,100,120))
        exact=Image.new("L",base.size)
        ImageDraw.Draw(exact).rectangle((53,30,112,127),fill=255)
        base.paste((218,147,70),(0,0),exact)
        coarse=Image.new("L",base.size);ImageDraw.Draw(coarse).rectangle((49,34,117,131),fill=255)
        result,r=refine(base,coarse,7)
        self.assertTrue(r["accepted"])
        self.assertGreater(iou(result,exact),iou(coarse,exact)+.08)
        self.assertEqual(result.getpixel((5,5)),0)
        self.assertEqual(result.getpixel((80,80)),255)
        self.assertEqual(refine(base,coarse,7)[0].tobytes(),result.tobytes())

    def test_flat_and_thin_masks_fallback(self):
        im=Image.new("RGB",(180,160),(80,90,90))
        coarse=Image.new("L",im.size);ImageDraw.Draw(coarse).rectangle((40,35,120,125),fill=255)
        out,r=refine(im,coarse,6)
        self.assertEqual(out.tobytes(),coarse.tobytes())
        self.assertFalse(r["accepted"])
        narrow=Image.new("L",im.size);ImageDraw.Draw(narrow).rectangle((78,30,79,135),fill=255)
        out,r=refine(im,narrow,6)
        self.assertEqual(r["status"],"insufficient_foreground_seed")
        self.assertEqual(out.tobytes(),narrow.tobytes())
        for setting in ({"method":METHOD,"radius":0}, {"method":METHOD,"radius":True},{"method":"magic","radius":.006}):
            with self.assertRaises(ValueError):validate(setting)

    def test_real_render_and_fingerprint(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_VISUAL_ROOT":str(Path(tmp)/"assets")}):
            root=Path(tmp)
            base=Image.new("RGB",(360,640),(30,80,100))
            ImageDraw.Draw(base).rectangle((165,140,195,500),fill=(210,180,120))
            source=base.copy()
            ImageDraw.Draw(source).rectangle((30,270,100,370),fill=(230,25,20))
            def bind(im):
                b=io.BytesIO();im.save(b,format="PNG");return stage(b.getvalue())
            b,s=bind(base),bind(source);p=root/"base.png";base.save(p)
            region={"id":"post","polygon":[[160/360,.22],[200/360,.22],[200/360,.78],[160/360,.78]],
                    "refine":{"method":METHOD,"radius":.018}}
            motion={"effect":"layered_scene","source":s,"detail_source":None,"single_shot":True,"flow":None,
                "cut_fraction":.5,"wide":{"focus":[.5,.5],"zoom":1,"end_zoom":1},"detail":{"focus":[.5,.5],"zoom":1},
                "actors":[{"polygon":[[30/360,270/640],[100/360,270/640],[100/360,370/640],[30/360,370/640]],
                            "path":[{"at":0,"center":[.2,.5],"scale":1},{"at":1,"center":[.8,.5],"scale":1}]}],
                "foreground":{"wide":[region],"detail":[]}}
            plan={"schema_version":1,"title":"Segmentation","format":"vertical","tts":"espeak","stock":False,
                "scenes":[{"scene_id":"actor","narration":"The actor moves behind the post.","subject":"actor","action":"moving","setting":"workshop",
                           "media_strategy":"provided_image","visual_asset":{**b,"motion":motion}}]}
            coarse=copy.deepcopy(plan);coarse["scenes"][0]["visual_asset"]["motion"]["foreground"]["wide"][0].pop("refine")
            self.assertNotEqual(_input(plan,"actor",360)[1],_input(coarse,"actor",360)[1])
            evidence=render(p,root/"clip.mp4",(360,640),2.4,motion)["foreground_occlusion"]["wide"]
            self.assertTrue(evidence["boundary_refinement"][0]["accepted"])
            self.assertTrue(evidence["overlap_observed"])
            self.assertTrue(all(x["changed_core_pixels_after"]==0 for x in evidence["samples"]))
