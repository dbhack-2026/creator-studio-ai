"""Directional hinge motion through the actual script/clip/preview pipeline."""
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageChops, ImageStat
from creator_studio.engine import run, validate
from creator_studio.planner import explicit_hinge_direction, plan_script
from creator_studio.production import produce_script

CASES = [
    ("Architecture", "A hinged door opens slowly.", "door_open", "hinge_open"),
    ("Architecture", "A hinged door closes slowly.", "door_close", "hinge_close"),
    ("Container design", "The hinged lid opens gently.", "lid_open", "hinge_open"),
    ("Container design", "The hinged lid closes gently.", "lid_close", "hinge_close"),
]


def tone(text, path, *args, **kwargs):
    run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
         "sine=frequency=220:duration=1.2", "-ar", "24000", str(path)])


def distance(a,b):
    return sum(ImageStat.Stat(ImageChops.difference(a,b)).mean)/3


class HingeDirectionTests(unittest.TestCase):
    def test_conservative_hinge_contract(self):
        for title, script, model, motion in CASES:
            self.assertEqual(explicit_hinge_direction(script), (motion, model))
            with patch("creator_studio.planner.studio_enabled", return_value=True):
                plan = plan_script(title, script, stock=True)
            shot = plan["scenes"][0]
            self.assertEqual(shot["narration"], script)
            self.assertEqual(shot["graphic"]["studio_model"], model)
            self.assertEqual(shot["graphic"]["motion"], motion)
            self.assertEqual(validate(plan), plan)
            with patch("creator_studio.planner.studio_enabled", return_value=False):
                fallback = plan_script(title, script)["scenes"][0]["graphic"]
            self.assertEqual(fallback["motion"], motion)
            self.assertNotIn("studio_model", fallback)
            shot["graphic"]["motion"] = "hinge_close" if motion == "hinge_open" else "hinge_open"
            with self.assertRaises(ValueError):
                validate(plan)
        for bad in ("The door opens.", "The sliding door opens slowly.",
                    "The hinged lid does not close.", "A hinged lid might open.",
                    "Does a hinged lid open?", "A hinged door opens and closes.",
                    "A hinged door opens onto the road.", "The market opens.",
                    "The hinged door opens faster than the other one."):
            self.assertIsNone(explicit_hinge_direction(bad), bad)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_actual_reversible_hinge_previews(self):
        native = os.getenv("CREATOR_TEST_NATIVE_HINGE") == "1"
        if native:
            self.assertTrue(shutil.which("blender"), "Native acceptance requires Blender")

        def preview(root, title, script):
            result = produce_script(title, script, root, format="landscape")
            self.assertEqual(result["status"], "preview_ready")
            self.assertFalse(result["published"])
            self.assertFalse(result["editorially_verified"])
            self.assertFalse(list(root.rglob("approval.json")))
            self.assertEqual(result["preview"]["review_status"], "draft_not_approved")
            clip = result["preview"]["clips"][0]
            self.assertFalse(clip["credits"])
            movie = root / result["preview_path"]
            run(["ffmpeg","-v","error","-xerror","-i",str(movie),"-f","null","-"])
            frames = []
            for i, timestamp in enumerate((0., .36, .76, 1.10)):
                png = root / f"frame-{i}.png"
                run(["ffmpeg","-v","error","-ss",str(timestamp),"-i",str(movie),
                     "-frames:v","1",str(png)])
                with Image.open(png) as im:
                    self.assertEqual(im.size,(640,360))
                    frames.append(im.convert("RGB").crop((110,32,530,212)))
            return clip["visual_source"], result["preview"]["quality"]["duration"], frames

        with tempfile.TemporaryDirectory() as tmp, patch("creator_studio.engine.speak",tone), \
             patch.dict(os.environ, {"CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"0"}):
            root=Path(tmp)
            directed={"2d":{}, "3d":{}}
            for i,(title,script,model,motion) in enumerate(CASES):
                with self.subTest(model=model):
                    with patch("creator_studio.planner.explicit_hinge_direction",return_value=None):
                        base, bd, _ = preview(root/f"{i}-base",title,script)
                    self.assertEqual(base["composition_method"],"kinetic_narration")
                    for enabled in ([False,True] if native else [False]):
                        mode="3d" if enabled else "2d"
                        with patch.dict(os.environ,{"CREATOR_SCHEMATIC_3D":"1" if enabled else "0"}):
                            shot, dur, frames = preview(root/f"{i}-{mode}",title,script)
                        self.assertEqual(shot["schematic_motion"],motion)
                        self.assertTrue(shot["schematic_is_abstract"])
                        self.assertFalse(shot["subject_motion_verified"])
                        self.assertAlmostEqual(dur,bd,delta=.05)
                        if enabled:
                            self.assertEqual(shot["schematic_render_actual"],"studio_3d")
                            self.assertEqual(shot["schematic_model_actual"],model)
                            self.assertEqual(shot["schematic_camera_actual"],"fixed")
                        else:
                            self.assertNotIn("schematic_model_actual",shot)
                        delta=[distance(a,b) for a,b in zip(frames,frames[1:])]
                        self.assertGreaterEqual(sum(x>1.5 for x in delta),2)
                        self.assertGreater(distance(frames[0],frames[-1]),5)
                        directed[mode][model]=frames
                        print(model,mode,"RGB delta",[round(x,2) for x in delta],
                              "endpoint",round(distance(frames[0],frames[-1]),2),flush=True)
            for mode in (["2d","3d"] if native else ["2d"]):
                for actor in ("door","lid"):
                    opening=directed[mode][actor+"_open"]
                    closing=directed[mode][actor+"_close"]
                    same=distance(opening[0],closing[0])+distance(opening[-1],closing[-1])
                    reversed_path=distance(opening[0],closing[-1])+distance(opening[-1],closing[0])
                    self.assertLess(reversed_path,same*.55)
                    print(actor,mode,"same vs reversed endpoints",round(same,2),round(reversed_path,2),flush=True)
            if native:
                self.assertGreater(distance(directed["3d"]["door_open"][0],
                                            directed["3d"]["lid_open"][0]),5)
