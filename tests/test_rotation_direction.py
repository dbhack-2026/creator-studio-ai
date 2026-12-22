"""Actual decoded rotation previews; synthetic narration, original geometry."""
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageChops, ImageStat
from creator_studio.engine import run, validate
from creator_studio.planner import explicit_rotation_model, plan_script
from creator_studio.production import produce_script

CASES = [
    ("Clean energy", "Wind turbine blades rotate offshore.", "turbine_rotor"),
    ("Cycle workshop", "A spoked wheel spins in place.", "spoked_wheel"),
    ("Mechanical design", "Two gears rotate together.", "gear_pair"),
]


def short_tone(text, path, *args, **kwargs):
    run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
         "sine=frequency=220:duration=1.25", "-ar", "24000", str(path)])


class RotationDirectionTests(unittest.TestCase):
    def test_conservative_planning(self):
        for title, script, model in CASES:
            self.assertEqual(explicit_rotation_model(script), model)
            for stock in (True, False):
                with patch("creator_studio.planner.studio_enabled", return_value=True):
                    plan = plan_script(title, script, stock=stock)
                shot = plan["scenes"][0]
                self.assertEqual(shot["narration"], script)
                self.assertEqual(shot["graphic"]["studio_model"], model)
                self.assertEqual(shot["graphic"]["motion"], "rotation")
                self.assertEqual(validate(plan), plan)
                with patch("creator_studio.planner.studio_enabled", return_value=False):
                    off = plan_script(title, script, stock=stock)["scenes"][0]
                self.assertEqual(off["graphic"]["motion"], "rotation")
                self.assertNotIn("studio_model", off["graphic"])
        for text in ("The wheel turns the discussion around.", "The spoked wheel rolls down the road.",
                     "Wind turbine blades might rotate offshore.", "Two gears do not rotate together.",
                     "Do two gears rotate together?", "Two gears rotate and break.",
                     "A turbine rotates.", "The spoked wheel turns left.",
                     "The wind turbine blades rotate offshore, then stop."):
            with self.subTest(text=text):
                self.assertIsNone(explicit_rotation_model(text))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_actual_cpu_rotation_previews(self):
        def preview(root, title, script):
            result = produce_script(title, script, root, format="landscape")
            self.assertEqual(result["status"], "preview_ready")
            self.assertFalse(result["published"])
            clip = result["preview"]["clips"][0]
            self.assertFalse(result["editorially_verified"])
            self.assertEqual(result["preview"]["review_status"], "draft_not_approved")
            self.assertFalse(list(root.rglob("approval.json")))
            self.assertFalse(clip["credits"])
            movie = root / result["preview_path"]
            run(["ffmpeg", "-v", "error", "-xerror", "-i", str(movie), "-f", "null", "-"])
            frames = []
            for i, timestamp in enumerate((.12, .40, .69, .98)):
                path = root / f"sample-{i}.png"
                run(["ffmpeg", "-v", "error", "-ss", str(timestamp), "-i", str(movie),
                     "-frames:v", "1", str(path)])
                with Image.open(path) as im:
                    frames.append(im.convert("RGB").crop((110, 50, 530, 220)))
            deltas = [sum(ImageStat.Stat(ImageChops.difference(a,b)).mean)/3
                      for a,b in zip(frames,frames[1:])]
            return clip["visual_source"], result["preview"]["quality"]["duration"], frames, deltas

        with tempfile.TemporaryDirectory() as tmp, patch("creator_studio.engine.speak", short_tone), \
             patch.dict(os.environ, {"CREATOR_CLOUD":"0", "CREATOR_SCHEMATIC_3D":"0"}):
            base = Path(tmp)
            native_available = os.getenv("CREATOR_TEST_NATIVE_ROTATION")=="1"
            if native_available:
                self.assertTrue(shutil.which("blender"), "Native acceptance requires Blender")
            native_frames = []
            for i, (title, script, model) in enumerate(CASES):
                with self.subTest(model=model):
                    with patch("creator_studio.planner.explicit_rotation_model", return_value=None):
                        before, bd, _, bdelta = preview(base/f"{i}-before", title, script)
                    self.assertEqual(before["composition_method"], "kinetic_narration")
                    after, ad, frames, delta = preview(base/f"{i}-2d", title, script)
                    self.assertEqual(after["schematic_motion"], "rotation")
                    self.assertTrue(after["schematic_is_abstract"])
                    self.assertFalse(after["subject_motion_verified"])
                    self.assertNotIn("schematic_model_actual", after)
                    self.assertAlmostEqual(bd, ad, delta=.05)
                    self.assertGreaterEqual(sum(x>1.5 for x in delta), 2)
                    print(model, "2D body RGB delta", [round(x,2) for x in bdelta],
                          "->", [round(x,2) for x in delta], flush=True)
                    if native_available:
                        with patch.dict(os.environ, {"CREATOR_SCHEMATIC_3D":"1"}):
                            shot, nd, nf, native_delta = preview(base/f"{i}-3d", title, script)
                        self.assertEqual(shot["schematic_render_actual"], "studio_3d")
                        self.assertEqual(shot["schematic_model_actual"], model)
                        self.assertEqual(shot["schematic_camera_actual"], "fixed")
                        self.assertEqual(shot["schematic_annotation_actual"], "captions_only")
                        self.assertFalse(shot["subject_motion_verified"])
                        self.assertAlmostEqual(nd, bd, delta=.05)
                        self.assertGreaterEqual(sum(x>1.5 for x in native_delta), 2)
                        native_frames.append(nf[0])
                        print(model, "native body RGB delta", [round(x,2) for x in native_delta], flush=True)
            if native_available:
                # A fixed-camera rendered frame must visibly differ across models.
                for a,b in zip(native_frames,native_frames[1:]):
                    self.assertGreater(sum(ImageStat.Stat(ImageChops.difference(a,b)).mean)/3, 5)
