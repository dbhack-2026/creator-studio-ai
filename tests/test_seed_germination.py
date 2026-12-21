"""Subject-specific growth, strict direction and real encoded fallback evidence."""
import copy
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from creator_studio.engine import render, run, validate
from creator_studio.planner import plan_script
from creator_studio.clips import _input
from test_web_handoff import tone

SCRIPT = "First seeds absorb water, then roots grow, finally shoots emerge."


class SeedGerminationTests(unittest.TestCase):
    def test_select_only_explicit_positive_ordered_growth(self):
        with patch.dict(os.environ, {"CREATOR_CLOUD":"0", "CREATOR_SCHEMATIC_3D":"1"}):
            for script in (SCRIPT, "First a seed swells, next roots extend, finally shoots rise."):
                with self.subTest(script=script):
                    plan=plan_script("Plant growth",script)
                    g=plan["scenes"][0]["graphic"]
                    self.assertEqual(g["studio_model"],"seed_germination")
                    self.assertEqual(g["studio_camera"],"fixed")
                    self.assertEqual(g["studio_annotation"],"captions_only")
                    self.assertEqual(validate(plan),plan)
                    self.assertEqual(plan["scenes"][0]["narration"],script)
            for script in (
                "First seeds absorb water, then shoots emerge, finally roots grow.",
                "First seeds absorb nutrients, then roots grow, finally shoots emerge.",
                "First seeds absorb water, then roots do not grow, finally shoots emerge.",
                "First seeds swell, then roots grow, finally shoots won't emerge.",
                "First seeds absorb water, then roots grow.",
                "First packets enter, then routers forward them, finally receivers accept them.",
            ):
                with self.subTest(script=script):
                    g=plan_script("Process",script)["scenes"][0]["graphic"]
                    self.assertNotEqual(g.get("studio_model"),"seed_germination")
        with patch.dict(os.environ,{"CREATOR_CLOUD":"1","CREATOR_SCHEMATIC_3D":"1"}):
            self.assertNotIn("studio_model",plan_script("Plant growth",SCRIPT)["scenes"][0]["graphic"])

    def test_contract_and_clip_identity(self):
        with patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"1"}):
            p=plan_script("Plant growth",SCRIPT+" This is the conclusion.")
            old=copy.deepcopy(p)
            del old["scenes"][0]["graphic"]["studio_model"]
            self.assertNotEqual(_input(p,"scene-01",360)[1],_input(old,"scene-01",360)[1])
            self.assertEqual(_input(p,"scene-02",360)[1],_input(old,"scene-02",360)[1])
            for key,value in (("labels",p["scenes"][0]["graphic"]["labels"][:2]),("motion","rotation")):
                bad=copy.deepcopy(p);bad["scenes"][0]["graphic"][key]=value
                with self.assertRaises(ValueError):
                    validate(bad)

    def test_fallback_preserves_claim_boundary(self):
        with patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"1"}):
            p=plan_script("Plant growth",SCRIPT)
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"CREATOR_SCHEMATIC_3D":"0"}), patch("creator_studio.engine.speak",tone):
            folder=Path(tmp)/"out"
            r=render(p,folder,360)
            s=r["visual_sources"][0]
            self.assertEqual(s["schematic_model_requested"],"seed_germination")
            self.assertEqual(s["schematic_render_actual"],"diagram_2d")
            self.assertIsNone(s["schematic_model_actual"])
            self.assertFalse(s["subject_motion_verified"])
            run(["ffmpeg","-v","error","-xerror","-i",str(folder/"final.mp4"),"-f","null","-"])

    @unittest.skipUnless(os.getenv("CREATOR_TEST_NATIVE_3D")=="1","optional CPU Blender acceptance")
    def test_native_growth_export(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"1"}), patch("creator_studio.engine.speak",tone):
            folder=Path(tmp)/"out"
            r=render(plan_script("Plant growth",SCRIPT),folder,360)
            s=r["visual_sources"][0]
            self.assertEqual(s["schematic_model_actual"],"seed_germination")
            self.assertEqual(s["schematic_native_frames"],36)
            self.assertFalse(s["subject_motion_verified"])
            self.assertFalse(s["editorial_quality_verified"])
            self.assertFalse(r["credits"])
            video=folder/"final.mp4"
            run(["ffmpeg","-v","error","-xerror","-i",str(video),"-f","null","-"])
            # Green shoot pixels above captions must appear late rather than
            # measuring text changes. Fixed camera and quiet background.
            counts=[]
            for k,f in enumerate((.12,.96)):
                png=folder/f"sample-{k}.png"
                run(["ffmpeg","-v","error","-ss",str(s["duration_seconds"]*f),
                     "-i",str(video),"-frames:v","1",str(png)])
                with Image.open(png) as image:
                    im=image.convert("RGB")
                    counts.append(sum(1 for r,g,b in im.crop((0,0,im.width,int(im.height*.60))).getdata()
                                      if g>75 and g>1.28*r and g>1.25*b))
            self.assertGreater(counts[1]-counts[0],100)
