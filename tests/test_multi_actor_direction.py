"""Bounded sequential local poses and actual generic production previews."""
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageChops, ImageStat
from creator_studio.engine import run, validate
from creator_studio.object_choreography import actor_pose, lid_tray_poses, gate_cart_poses
from creator_studio.planner import explicit_multi_actor_model, plan_script
from creator_studio.production import produce_script

CASES = [
    ("Container design", "First the hinged lid opens, then the tray rises, finally the tray lowers.", "lid_tray"),
    ("Workshop logistics", "First the hinged gate opens, then a cart passes, finally the gate closes.", "gate_cart"),
]


def tone(text, path, *args, **kwargs):
    run(["ffmpeg","-v","error","-y","-f","lavfi","-i",
         "sine=frequency=220:duration=2.1","-ar","24000",str(path)])


def difference(a,b):
    return sum(ImageStat.Stat(ImageChops.difference(a,b)).mean)/3


class MultiActorDirectionTests(unittest.TestCase):
    def test_ordered_independent_tracks(self):
        starts=[0.,1.,2.]
        duration=3.
        for poses, first, second in ((lid_tray_poses,"lid","tray"),(gate_cart_poses,"gate","cart")):
            with self.subTest(first=first):
                initial=poses(starts,duration,0.)
                mid_first=poses(starts,duration,.5)
                at_second=poses(starts,duration,1.)
                mid_second=poses(starts,duration,1.5)
                at_third=poses(starts,duration,2.)
                end=poses(starts,duration,3.)
                self.assertNotEqual(initial[first][1],mid_first[first][1])
                self.assertEqual(initial[second],mid_first[second])
                self.assertEqual(at_second[first],mid_second[first])
                self.assertNotEqual(mid_second[second][0],at_second[second][0])
                self.assertEqual(mid_first[first][0],initial[first][0])
                if first=="lid":
                    self.assertEqual(at_third[first],end[first])
                    self.assertEqual(end[second],initial[second])
                else:
                    self.assertEqual(at_third[second],end[second])
                    self.assertEqual(end[first],initial[first])
                for bad in ([0.,0.,2.],[0.,2.,1.],[0.,1.],[0.,1.,3.]):
                    with self.assertRaises(ValueError):
                        poses(bad,duration,1.)
        with self.assertRaises(ValueError):
            actor_pose([(0.,(0.,0.,0.)),(1.,(0.,0.,0.))],
                       [(0.,(0.,0.,0.)),(1.,(99.,0.,0.))],.5)

    def test_planner_and_contract(self):
        for title, script, model in CASES:
            self.assertEqual(explicit_multi_actor_model(script),model)
            with patch("creator_studio.planner.studio_enabled",return_value=True):
                plan=plan_script(title,script,stock=True)
            scene=plan["scenes"][0]
            self.assertEqual(scene["narration"],script)
            self.assertEqual(scene["graphic"]["studio_model"],model)
            self.assertEqual(len(scene["graphic"]["labels"]),3)
            self.assertEqual(validate(plan),plan)
            scene["graphic"]["labels"].pop()
            with self.assertRaises(ValueError):
                validate(plan)
        for script in ("First the hinged lid opens, then the tray rises, finally the lid closes.",
                       "First the hinged gate opens, then a cart might pass, finally the gate closes.",
                       "First the hinged gate opens, then a cart passes, finally the gate does not close.",
                       "First the gate opens, then a cart passes, finally the gate closes.",
                       "First the hinged lid opens, then the tray lowers, finally the tray rises."):
            self.assertIsNone(explicit_multi_actor_model(script))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_actual_multi_actor_previews(self):
        native=os.getenv("CREATOR_TEST_NATIVE_MULTI_ACTOR")=="1"
        if native:
            self.assertTrue(shutil.which("blender"),"Native acceptance requires Blender")

        def preview(root,title,script):
            result=produce_script(title,script,root,format="landscape")
            self.assertEqual(result["status"],"preview_ready")
            self.assertFalse(result["published"])
            self.assertFalse(result["editorially_verified"])
            self.assertFalse(list(root.rglob("approval.json")))
            self.assertEqual(result["preview"]["review_status"],"draft_not_approved")
            clip=result["preview"]["clips"][0]
            self.assertFalse(clip["credits"])
            movie=root/result["preview_path"]
            run(["ffmpeg","-v","error","-xerror","-i",str(movie),"-f","null","-"])
            frames=[]
            # First phase, second phase and third phase sampled separately.
            for i,timestamp in enumerate((.05,.70,1.32,2.0)):
                png=root/f"sample-{i}.png"
                run(["ffmpeg","-v","error","-ss",str(timestamp),"-i",str(movie),"-frames:v","1",str(png)])
                with Image.open(png) as im:
                    self.assertEqual(im.size,(640,360))
                    frames.append(im.convert("RGB").crop((110,25,530,215)))
            return clip["visual_source"],result["preview"]["quality"]["duration"],frames

        with tempfile.TemporaryDirectory() as tmp, patch("creator_studio.engine.speak",tone), \
             patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"0"}):
            root=Path(tmp)
            native_first=[]
            for i,(title,script,model) in enumerate(CASES):
                with self.subTest(model=model):
                    base,bd,_=preview(root/f"{i}-2d",title,script)
                    self.assertEqual(base["schematic_motion"],"stage_progression")
                    self.assertNotIn("schematic_choreography_actual",base)
                    if native:
                        baseline=os.getenv("CREATOR_TEST_NATIVE_BASELINE","1")=="1"
                        if baseline:
                            with patch.dict(os.environ,{"CREATOR_SCHEMATIC_3D":"1"}), \
                                 patch("creator_studio.planner.explicit_multi_actor_model",return_value=None):
                                before, prev_dur, prev_frames=preview(root/f"{i}-generic",title,script)
                            self.assertEqual(before["schematic_render_actual"],"studio_3d")
                            self.assertEqual(before["schematic_model_actual"],"generic")
                            self.assertNotIn("schematic_choreography_actual",before)
                        with patch.dict(os.environ,{"CREATOR_SCHEMATIC_3D":"1"}):
                            shot,dur,frames=preview(root/f"{i}-native",title,script)
                        self.assertEqual(shot["schematic_model_actual"],model)
                        self.assertEqual(shot["schematic_camera_actual"],"fixed")
                        self.assertEqual(shot["schematic_choreography_actual"],"independent_actor_pose_tracks_v1")
                        self.assertFalse(shot["subject_motion_verified"])
                        self.assertAlmostEqual(dur,bd,delta=.05)
                        deltas=[difference(a,b) for a,b in zip(frames,frames[1:])]
                        self.assertGreaterEqual(sum(x>2 for x in deltas),3)
                        native_first.append(frames[0])
                        if baseline:
                            self.assertAlmostEqual(dur,prev_dur,delta=.05)
                            generic=[difference(a,b) for a,b in zip(prev_frames,prev_frames[1:])]
                            self.assertGreater(difference(prev_frames[0],frames[0]),5)
                            print(model,"generic/narration-specific body RGB delta",
                                  [round(x,2) for x in generic],"->",[round(x,2) for x in deltas],flush=True)
                        else:
                            print(model,"native subject-region RGB delta",
                                  [round(x,2) for x in deltas],flush=True)
            if native:
                self.assertGreater(difference(*native_first),5)
