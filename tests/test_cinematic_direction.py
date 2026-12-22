"""Narration-beat camera and lighting direction; native and fallback evidence."""
import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from creator_studio.cinematic_direction import reveal_pose, ESTABLISH, FOLLOW, RESOLVE, SETTLE
from creator_studio.engine import render, run, validate
from creator_studio.clips import _input
from creator_studio.planner import plan_script
from creator_studio.studio_schematic import render_studio
from PIL import Image
from test_web_handoff import tone

CASES = (
    ("Network","First the packet enters, then the router forwards it, finally the receiver accepts it.", "network_relay"),
    ("Transport","First the cargo moves through a channel, then cargo arrives at its destination.", "transport_channel"),
)


class CinematicDirectionTests(unittest.TestCase):
    def test_tracks_at_beats_and_bounds(self):
        for starts, duration, states in (
            ([0.,1.2],3.,(ESTABLISH,RESOLVE,SETTLE)),
            ([0.,.8,2.3],3.,(ESTABLISH,FOLLOW,RESOLVE,SETTLE)),
        ):
            for t,pose in zip([*starts,duration],states):
                for a,b in zip(reveal_pose(starts,duration,t),pose):
                    self.assertAlmostEqual(a,b)
            for i in range(301):
                yaw,scale,key,fill,rim=reveal_pose(starts,duration,i*.01)
                self.assertTrue(-.241<=yaw<=.301 and 1<=scale<=1.141)
                self.assertTrue(all(.86<=g<=1.17 for g in (key,fill,rim)))
            for beat in starts[1:]:
                before=reveal_pose(starts,duration,beat-.0001)
                after=reveal_pose(starts,duration,beat+.0001)
                self.assertLess(max(abs(a-b) for a,b in zip(before,after)),.00001)
        for starts,duration in (([0.,0.],3.),([.1,1.],3.),([0.,3.],3.),([0.,1.,2.,3.],4.)):
            with self.assertRaises(ValueError):
                reveal_pose(starts,duration,0.)

    def test_planner_contract_and_clip_identity(self):
        with patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"1"}):
            for title,script,model in CASES:
                p=plan_script(title,script+" This is the conclusion.")
                g=p["scenes"][0]["graphic"]
                self.assertEqual(g["studio_camera"],"story_reveal")
                self.assertEqual(g["studio_model"],model)
                self.assertEqual(validate(p),p)
                old=copy.deepcopy(p)
                old["scenes"][0]["graphic"]["studio_camera"]="arc"
                self.assertNotEqual(_input(p,"scene-01",360)[1],_input(old,"scene-01",360)[1])
                self.assertEqual(_input(p,"scene-02",360)[1],_input(old,"scene-02",360)[1])
                bad=copy.deepcopy(p)
                bad["scenes"][0]["graphic"]["motion"]="rotation"
                bad["scenes"][0]["graphic"].pop("studio_model")
                bad["scenes"][0]["graphic"]["labels"]=g["labels"][:2]
                with self.assertRaises(ValueError):
                    validate(bad)
            seed=plan_script("Plants","First seeds absorb water, then roots grow, finally shoots emerge.")
            self.assertEqual(seed["scenes"][0]["graphic"]["studio_camera"],"fixed")

    def test_actual_2d_fallback_never_claims_camera_track(self):
        with patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"1"}):
            p=plan_script(*CASES[0][:2])
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"CREATOR_SCHEMATIC_3D":"0"}), patch("creator_studio.engine.speak",tone):
            folder=Path(tmp)/"out"
            r=render(p,folder,360)
            shot=r["visual_sources"][0]
            self.assertEqual(shot["schematic_camera_requested"],"story_reveal")
            self.assertIsNone(shot["schematic_camera_actual"])
            self.assertNotIn("schematic_direction_actual",shot)
            self.assertEqual(shot["schematic_render_actual"],"diagram_2d")
            run(["ffmpeg","-v","error","-xerror","-i",str(folder/"final.mp4"),"-f","null","-"])

    def test_rejects_native_edge_clipping_before_encoding(self):
        calls=[]
        def worker(args,timeout):
            calls.append(args[0])
            job=json.loads(Path(args[-1]).read_text())
            im=Image.new("RGBA",(job["native_size"],job["native_size"]),(0,0,0,0))
            # Exactly at the frame edge: do not silently crop the model.
            im.putpixel((0,20),(255,255,255,255))
            im.save(Path(job["output"])/"native-0000.png")

        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{
            "CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"1"
        }), patch("creator_studio.studio_schematic.shutil.which",return_value="blender"):
            target=Path(tmp)/"out.mp4"
            evidence={}
            method,reason=render_studio(target,["first beat","second beat"],[0.,.5],
                "stage_progression",(360,640),None,1.,worker,None,
                camera="story_reveal",look="cinematic",annotation="captions_only",evidence=evidence)
            self.assertIsNone(method)
            self.assertEqual(reason,"studio_render_failed")
            self.assertEqual(calls,["blender"])
            self.assertFalse(target.exists())
            self.assertEqual(evidence,{})

    @unittest.skipUnless(os.getenv("CREATOR_TEST_NATIVE_3D")=="1","optional CPU native render")
    def test_native_directed_exports(self):
        for title,script,model in CASES:
            with self.subTest(model=model), tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"1"}), patch("creator_studio.engine.speak",tone):
                folder=Path(tmp)/"out"
                r=render(plan_script(title,script),folder,360)
                shot=r["visual_sources"][0]
                self.assertEqual(shot["schematic_model_actual"],model)
                self.assertEqual(shot["schematic_camera_actual"],"story_reveal")
                self.assertEqual(shot["schematic_direction_actual"],"narration_beats_v1")
                self.assertLessEqual(shot["schematic_native_frames"],48)
                self.assertFalse(shot["editorial_quality_verified"])
                run(["ffmpeg","-v","error","-xerror","-i",str(folder/"final.mp4"),"-f","null","-"])
