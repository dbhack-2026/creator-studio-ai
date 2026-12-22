"""Multi-actor assembly direction and bounded native acceptance."""
import copy
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from creator_studio.object_choreography import assembly_poses, sample_track
from creator_studio.engine import render, run, validate
from creator_studio.clips import _input
from creator_studio.planner import plan_script
from test_web_handoff import tone

SCRIPT="First the base rests, then the parts align, finally the cover closes."


class ObjectChoreographyTests(unittest.TestCase):
    def test_ordered_tracks(self):
        starts=[0.,1.,2.]
        origin=assembly_poses(starts,3.,0.)
        middle=assembly_poses(starts,3.,1.5)
        dock=assembly_poses(starts,3.,2.)
        end=assembly_poses(starts,3.,3.)
        self.assertLess(abs(middle["left"][0]),abs(origin["left"][0]))
        self.assertLess(abs(middle["right"][0]),abs(origin["right"][0]))
        self.assertEqual(middle["cover"],origin["cover"])
        self.assertAlmostEqual(dock["left"][0],-.66)
        self.assertAlmostEqual(dock["right"][0],.66)
        self.assertAlmostEqual(dock["left"][2],.125)
        self.assertEqual(dock["left"],end["left"])
        self.assertLess(end["cover"][2],dock["cover"][2])
        for t in (0.,.5,1.,1.25,1.5,1.75,2.,2.5,3.):
            p=assembly_poses(starts,3.,t)
            self.assertGreaterEqual(p["right"][0]-p["left"][0],1.32-1e-9)
        for invalid in ([0.,0.,2.],[0.,1.],[0.,1.,3.]):
            with self.assertRaises(ValueError):
                assembly_poses(invalid,3.,0.)
        with self.assertRaises(ValueError):
            sample_track([(0.,(0.,0.,0.)),(1.,(9.,0.,0.))],.5)

    def test_planner_and_cache(self):
        with patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"1"}):
            p=plan_script("Assembly",SCRIPT+" This is the conclusion.")
            g=p["scenes"][0]["graphic"]
            self.assertEqual(g["studio_model"],"component_assembly")
            self.assertEqual(g["studio_camera"],"story_reveal")
            self.assertEqual(validate(p),p)
            old=copy.deepcopy(p)
            del old["scenes"][0]["graphic"]["studio_model"]
            self.assertNotEqual(_input(p,"scene-01",360)[1],_input(old,"scene-01",360)[1])
            self.assertEqual(_input(p,"scene-02",360)[1],_input(old,"scene-02",360)[1])
            for script in ("First the base rests, then the cover closes, finally the parts align.",
                           "First the base rests, then the parts do not align, finally the cover closes."):
                self.assertNotEqual(plan_script("Assembly",script)["scenes"][0]["graphic"].get("studio_model"),"component_assembly")
            bad=copy.deepcopy(p)
            bad["scenes"][0]["graphic"]["labels"]=g["labels"][:2]
            with self.assertRaises(ValueError):
                validate(bad)

    def test_encoded_fallback_never_claims_assembly(self):
        with patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"1"}):
            p=plan_script("Assembly",SCRIPT)
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"CREATOR_SCHEMATIC_3D":"0"}), patch("creator_studio.engine.speak",tone):
            folder=Path(tmp)/"out"
            r=render(p,folder,360)
            shot=r["visual_sources"][0]
            self.assertEqual(shot["schematic_model_requested"],"component_assembly")
            self.assertIsNone(shot["schematic_model_actual"])
            self.assertNotIn("schematic_choreography_actual",shot)
            run(["ffmpeg","-v","error","-xerror","-i",str(folder/"final.mp4"),"-f","null","-"])

    @unittest.skipUnless(os.getenv("CREATOR_TEST_NATIVE_3D")=="1","optional native acceptance")
    def test_native_assembly(self):
        from PIL import Image, ImageChops, ImageStat
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"1"}), patch("creator_studio.engine.speak",tone):
            folder=Path(tmp)/"out"
            r=render(plan_script("Assembly",SCRIPT),folder,360)
            shot=r["visual_sources"][0]
            self.assertEqual(shot["schematic_model_actual"],"component_assembly")
            self.assertEqual(shot["schematic_choreography_actual"],"coordinated_assembly_v1")
            self.assertLessEqual(shot["schematic_native_frames"],48)
            self.assertFalse(shot["editorial_quality_verified"])
            video=folder/"final.mp4"
            run(["ffmpeg","-v","error","-xerror","-i",str(video),"-f","null","-"])
            frames=[]
            for i,fraction in enumerate((.12,.56,.96)):
                png=folder/f"sample-{i}.png"
                run(["ffmpeg","-v","error","-ss",str(shot["duration_seconds"]*fraction),"-i",str(video),"-frames:v","1",str(png)])
                with Image.open(png) as im:
                    frames.append(im.convert("RGB").crop((0,0,im.width,int(im.height*.60))))
            for a,b in zip(frames,frames[1:]):
                delta=sum(ImageStat.Stat(ImageChops.difference(a,b)).mean)/3
                self.assertGreater(delta,.5)
                print("Assembly decoded subject-region change:",round(delta,2),flush=True)
