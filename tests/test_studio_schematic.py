"""Studio 3D is an opt-in abstract fallback, not certified subject footage."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from creator_studio.engine import render, run, validate
from creator_studio.studio_schematic import render_studio
from creator_studio.planner import plan_script
from test_schematic_motion import CASES, project


class StudioSchematicTests(unittest.TestCase):
    def plan(self, case=CASES[0]):
        plan=project(case)
        plan["scenes"][0]["graphic"]["render_style"]="studio_3d"
        return plan

    def test_contract(self):
        p=self.plan()
        self.assertEqual(validate(validate(p)),validate(p))
        for bad in ("user_script", None, {}):
            p=self.plan()
            p["scenes"][0]["graphic"]["render_style"]=bad
            with self.assertRaises(ValueError):
                validate(p)
        p=self.plan()
        del p["scenes"][0]["graphic"]["motion"]
        with self.assertRaises(ValueError):
            validate(p)

    def test_planner_opt_in_on_explicit_chronology_only(self):
        with patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"1"}):
            plan=plan_script("Water cycle","First water evaporates, then clouds form.")
            self.assertEqual(plan["scenes"][0]["graphic"]["render_style"],"studio_3d")
            plan=plan_script("A turning point","The announcement turns the discussion around.")
            self.assertNotIn("render_style",plan["scenes"][0]["graphic"])
        with patch.dict(os.environ,{"CREATOR_CLOUD":"1","CREATOR_SCHEMATIC_3D":"1"}):
            plan=plan_script("Water cycle","First water evaporates, then clouds form.")
            self.assertNotIn("render_style",plan["scenes"][0]["graphic"])

    def test_disabled_cloud_and_failed_worker(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"shot.mp4"
            args=(path,["turns","movement"],[0,1],"rotation",(640,360),None,3,None,None)
            with patch.dict(os.environ,{"CREATOR_CLOUD":"1","CREATOR_SCHEMATIC_3D":"1"}), \
                    patch("creator_studio.studio_schematic.shutil.which") as which:
                self.assertEqual(render_studio(*args),(None,"studio_disabled"))
                which.assert_not_called()
            with patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"1"}), \
                    patch("creator_studio.studio_schematic.shutil.which",return_value=None):
                self.assertEqual(render_studio(*args),(None,"blender_unavailable"))
            with patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"1"}), \
                    patch("creator_studio.studio_schematic.shutil.which",return_value="/blender"):
                def fail(*a,**kw):
                    raise RuntimeError("worker failed")
                self.assertEqual(render_studio(*args[:7],fail,None),(None,"studio_render_failed"))
                self.assertEqual(render_studio(*args[:6],7,fail,None),(None,"studio_duration_outside_budget"))
            self.assertEqual(list(Path(d).iterdir()),[])

    def test_fallback_manifest_on_disabled_renderer(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{"CREATOR_SCHEMATIC_3D":"0"}):
            folder=Path(d)/"video"
            report=render(self.plan(),folder,360)
            shot=report["visual_sources"][0]
            self.assertEqual(shot["schematic_render_requested"],"studio_3d")
            self.assertEqual(shot["schematic_render_actual"],"diagram_2d")
            self.assertEqual(shot["schematic_render_reason"],"studio_disabled")
            self.assertFalse(shot["subject_motion_verified"])
            run(["ffmpeg","-v","error","-i",str(folder/"final.mp4"),"-f","null","-"])

    @unittest.skipUnless(os.getenv("CREATOR_TEST_NATIVE_3D")=="1","optional CPU Blender acceptance test")
    def test_native_actual_exports(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,
                {"CREATOR_SCHEMATIC_3D":"1","CREATOR_CLOUD":"0"}):
            for i,case in enumerate(CASES):
                with self.subTest(motion=case[-1]):
                    folder=Path(d)/str(i)
                    report=render(self.plan(case),folder,360)
                    shot=report["visual_sources"][0]
                    self.assertEqual(shot["composition_method"],"schematic_3d_"+case[-1])
                    self.assertEqual(shot["schematic_render_actual"],"studio_3d")
                    self.assertFalse(shot["subject_motion_verified"])
                    self.assertFalse(shot["editorial_quality_verified"])
                    self.assertFalse(report["credits"])
                    run(["ffmpeg","-v","error","-i",str(folder/"final.mp4"),"-f","null","-"])
                    self.assertFalse(list(folder.glob("studio-schematic-*")))
