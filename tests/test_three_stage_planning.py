"""Preserve explicit intermediate story beats in the dynamic platform."""
import copy
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageChops, ImageStat

from creator_studio.engine import render, run, validate
from creator_studio.planner import plan_script, explicit_three_stage_labels
from creator_studio.clips import _input
from test_original_continuity import voice

CASES = [
    ("Network", "First the packet enters, then the router forwards it, finally the receiver accepts it.",
     "then the router forwards it"),
    ("Bread", "First mix the flour, next knead the dough, finally bake the loaf.",
     "next knead the dough"),
    ("Volcano", "First magma rises, then pressure builds, finally lava erupts.",
     "then pressure builds"),
]


class ThreeStagePlanningTests(unittest.TestCase):
    def test_explicit_stages_preserve_narration_and_invalidate_only_changed_clip(self):
        with patch.dict(os.environ, {"CREATOR_CLOUD": "0", "CREATOR_SCHEMATIC_3D": "1"}):
            for title, script, middle in CASES:
                with self.subTest(title=title):
                    plan = plan_script(title, script + " This is the conclusion.")
                    self.assertEqual(" ".join(s["narration"] for s in plan["scenes"]), script + " This is the conclusion.")
                    g = plan["scenes"][0]["graphic"]
                    self.assertEqual(len(g["labels"]), 3)
                    self.assertEqual(g["labels"][1], middle)
                    self.assertEqual(g["motion"], "stage_progression")
                    self.assertEqual(validate(plan), plan)
                    previous = copy.deepcopy(plan)
                    previous["scenes"][0]["graphic"]["labels"].pop(1)
                    self.assertNotEqual(_input(previous, "scene-01", 360)[1], _input(plan, "scene-01", 360)[1])
                    self.assertEqual(_input(previous, "scene-02", 360)[1], _input(plan, "scene-02", 360)[1])
                    if title == "Network":
                        self.assertEqual(g["studio_model"], "network_relay")

    def test_does_not_invent_three_stages(self):
        for text in ("First water cools, then ice forms.",
                     "First place, next door and finally home.",
                     "First measure the width, then compare versus height, finally report results.",
                     "First rain fell; next; finally the sun returned.",
                     "It happened first, then he said finally the report came.",
                     "First alpha beta, then gamma delta, finally epsilon zeta, then eta theta."):
            with self.subTest(text=text):
                self.assertIsNone(explicit_three_stage_labels(text))

    def test_actual_encoded_three_stage_vs_two_stage(self):
        # Same script/voice fixture/length/resolution: inspect the intermediate
        # station in the decoded visual region, independent of caption text.
        env = {"CREATOR_CLOUD": "0", "CREATOR_SCHEMATIC_3D": "0"}
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, env), patch("creator_studio.engine.speak", voice):
            for i, (title, script, middle) in enumerate(CASES):
                with self.subTest(title=title):
                    plan = plan_script(title, script, format="landscape")
                    old = copy.deepcopy(plan)
                    old["scenes"][0]["graphic"]["labels"].pop(1)
                    results, crops = [], []
                    for version, spec in (("before", old), ("after", plan)):
                        folder = Path(tmp)/f"{i}-{version}"
                        result = render(spec, folder, 360)
                        video = folder/"final.mp4"
                        run(["ffmpeg", "-v", "error", "-xerror", "-i", str(video), "-f", "null", "-"])
                        shot = result["visual_sources"][0]
                        self.assertEqual(shot["composition_method"], "schematic_stage_progression")
                        self.assertFalse(shot["editorial_quality_verified"])
                        self.assertFalse(result["credits"])
                        png = folder/"visual.png"
                        run(["ffmpeg", "-v", "error", "-ss", "0.10", "-i", str(video), "-frames:v", "1", str(png)])
                        with Image.open(png) as im:
                            # Above narration captions and labels: middle
                            # physical station, appearing even before arrival.
                            crops.append(im.convert("RGB").crop((280, 107, 360, 187)))
                        results.append(result)
                    before, after = results
                    self.assertEqual(len(before["visual_sources"][0]["graphic_labels"]), 2)
                    self.assertEqual(after["visual_sources"][0]["graphic_labels"][1], middle)
                    self.assertAlmostEqual(before["duration"], after["duration"], delta=.01)
                    delta = sum(ImageStat.Stat(ImageChops.difference(*crops)).mean)/3
                    self.assertGreater(delta, 2.0)
                    print(title, "2 -> 3 stages; decoded middle region mean pixel change", round(delta, 2), flush=True)

    @unittest.skipUnless(os.getenv("CREATOR_TEST_NATIVE_3D") == "1", "optional native Blender acceptance")
    def test_automatic_native_network_three_stages(self):
        from test_web_handoff import tone
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
            "CREATOR_CLOUD": "0", "CREATOR_SCHEMATIC_3D": "1"
        }), patch("creator_studio.engine.speak", tone):
            title, script, middle = CASES[0]
            folder = Path(tmp)/"out"
            report = render(plan_script(title, script), folder, 360)
            shot = report["visual_sources"][0]
            self.assertEqual(shot["schematic_model_actual"], "network_relay")
            self.assertEqual(shot["schematic_annotation_actual"], "captions_only")
            self.assertEqual(shot["graphic_labels"][1], middle)
            self.assertEqual(len(shot["graphic_labels"]), 3)
            self.assertLessEqual(shot["schematic_native_frames"], 48)
            self.assertFalse(shot["subject_motion_verified"])
            self.assertFalse(shot["editorial_quality_verified"])
            run(["ffmpeg", "-v", "error", "-xerror", "-i", str(folder/"final.mp4"), "-f", "null", "-"])
