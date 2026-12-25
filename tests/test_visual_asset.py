"""Actual image handoff and clip production, no paid API or network."""
import base64
import copy
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw
from creator_studio.engine import render, run, validate
from creator_studio.production import produce_plan
from creator_studio.clips import _input
from creator_studio.visual_asset import stage_base64, load, briefs


class VisualAssetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.env = patch.dict(os.environ, {"CREATOR_CLOUD":"0", "CREATOR_VISUAL_ROOT":str(self.root/"images")})
        self.env.start()
        self.addCleanup(self.env.stop)
        # Distinct test colors for decoded pixel verification; not production artwork.
        im=Image.new("RGB",(720,1280),(15,60,200))
        ImageDraw.Draw(im).rectangle((100,100,620,600),fill=(230,140,30))
        buf=io.BytesIO()
        im.save(buf,format="PNG")
        self.data=buf.getvalue()
        self.asset=stage_base64(base64.b64encode(self.data).decode())
        self.plan={"schema_version":1,"title":"Visual handoff test","format":"vertical","tts":"espeak",
                   "production_profile":"editorial_v1","stock":False,"scenes":[
                       {"scene_id":"water","narration":"Water moves through pipes.",
                        "subject":"water pipes","action":"flowing","setting":"city",
                        "media_strategy":"provided_image","visual_asset":self.asset}]}

    def test_contract_and_content_address(self):
        p=validate(self.plan)
        self.assertEqual(validate(p),p)
        self.assertEqual(briefs(p)[0]["scene_id"],"water")
        self.assertIn("water pipes",briefs(p)[0]["image_brief"])
        self.assertEqual(stage_base64(base64.b64encode(self.data).decode()), self.asset)
        changed=copy.deepcopy(self.plan)
        changed["scenes"][0]["visual_asset"]["camera"]="pull"
        self.assertNotEqual(_input(p,"water",360)[1],_input(changed,"water",360)[1])
        with patch.dict(os.environ,{"CREATOR_CLOUD":"1"}):
            with self.assertRaises(ValueError): validate(p)
        with self.assertRaises(ValueError):
            stage_base64("not-valid")
        wrong=copy.deepcopy(p)
        wrong["scenes"][0]["visual_asset"]["file"]="../bad.png"
        with self.assertRaises(ValueError): validate(wrong)

    def test_tampered_image_fails(self):
        target=self.root/"images"/self.asset["file"]
        target.write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError,"SHA-256"):
            load(self.asset,self.root/"output.png",(360,640))
        self.assertFalse((self.root/"output.png").exists())

    def test_directed_motion_is_executed_by_production(self):
        plan=copy.deepcopy(self.plan)
        plan["scenes"][0]["visual_asset"]["motion"]={
            "effect":"directional_flow","polygon":[[.2,.2],[.8,.2],[.8,.42],[.2,.42]],
            "direction":[1,0],"focus":[.5,.33],"zoom":1.8,"cut_fraction":.4}
        self.assertNotEqual(_input(plan,"water",360)[1],_input(self.plan,"water",360)[1])
        def speech(text,path,*args,**kwargs):
            run(["ffmpeg","-v","error","-y","-f","lavfi","-i","sine=frequency=500:duration=2.4",
                 "-ar","24000",str(path)])
            return []
        with patch("creator_studio.engine.speak",side_effect=speech):
            report=produce_plan(plan,self.root/"animated",360)
        self.assertEqual(report["status"],"preview_ready")
        clip=report["preview"]["clips"][0]["visual_source"]
        self.assertEqual(clip["composition_method"],"provided_image_region_motion")
        self.assertEqual(clip["provided_visual"]["motion"]["method"],"masked_texture_and_directed_particles")
        self.assertFalse(clip["provided_visual"]["motion"]["physical_simulation"])
        self.assertFalse(report["editorially_verified"])

    def test_actual_production_uses_supplied_visual(self):
        def speech(text,path,*args,**kwargs):
            run(["ffmpeg","-v","error","-y","-f","lavfi","-i","sine=frequency=500:duration=2",
                 "-ar","24000",str(path)])
            return []
        with patch("creator_studio.engine.speak", side_effect=speech):
            report=produce_plan(self.plan,self.root/"work",360)
        self.assertEqual(report["status"],"preview_ready")
        clip=report["preview"]["clips"][0]["visual_source"]
        self.assertEqual(clip["kind"],"provided_original_image")
        self.assertTrue(clip["media_request_fulfilled"])
        self.assertEqual(clip["provided_visual"]["sha256"],self.asset["sha256"])
        self.assertFalse(clip["provided_visual"]["subject_motion_verified"])
        self.assertEqual(report["production_review"]["selected_scenes"][0]["provided_visual"]["sha256"],self.asset["sha256"])
        video=self.root/"work"/report["preview_path"]
        raw=run(["ffprobe","-v","error","-select_streams","v:0","-show_entries","stream=width,height","-of","csv=p=0",str(video)])
        self.assertEqual(raw.strip(),"360,640")
        frame=self.root/"frame.png"
        run(["ffmpeg","-v","error","-ss","0.5","-i",str(video),"-frames:v","1",str(frame)])
        with Image.open(frame) as im:
            r,g,b=im.convert("RGB").getpixel((180,180))
            self.assertGreater(r,b*1.5,"Expected the supplied orange area in encoded video")
        self.assertFalse(report["editorially_verified"])
        self.assertIn("insufficient_verified_footage_or_animated_3d",
                      report["production_review"]["presentation_proxy"]["blockers"])
        (self.root/"images"/self.asset["file"]).unlink()
        with patch("creator_studio.engine.speak",side_effect=speech):
            with self.assertRaisesRegex(ValueError,"Cannot open visual asset"):
                render(self.plan,self.root/"missing",360)
        self.assertFalse((self.root/"missing"/"final.mp4").exists())


if __name__ == "__main__":
    unittest.main()
