import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from creator_studio.clips import assemble_approved
from creator_studio.engine import validate
from creator_studio.planner import plan_script
from creator_studio.production import produce_script

TOPICS = [
    ("Volcanoes", "Magma rises through cracks in the crust. Then lava spreads across the surface."),
    ("Bread", "First mix flour and water. Then let the dough rise."),
    ("Solar panels", "Solar cells turn sunlight into electricity. Batteries store power whereas panels generate it."),
]


class ProductionTests(unittest.TestCase):
    def test_planning_preserves_narration_and_validates(self):
        for title, script in TOPICS:
            plan = plan_script(title, script)
            self.assertEqual(" ".join(s["narration"] for s in plan["scenes"]), script)
            self.assertEqual(validate(plan), plan)
            self.assertFalse(plan["stock"])
        self.assertEqual(plan_script(*TOPICS[-1])["scenes"][1]["visual_goal"], "compare")
        self.assertEqual(plan_script(*TOPICS[1])["scenes"][0]["visual_goal"], "explain_process")

    def test_end_to_end_three_unrelated_topics(self):
        with tempfile.TemporaryDirectory() as temp:
            for i, (title, script) in enumerate(TOPICS):
                root = Path(temp)/str(i)
                result = produce_script(title, script, root)
                self.assertEqual(result["status"], "preview_ready")
                self.assertEqual(result["new_renders"], 2)
                self.assertTrue((root/result["preview_path"]).is_file())
                self.assertEqual(result["preview"]["review_status"], "draft_not_approved")
                self.assertEqual(result["preview"]["caption_audit"]["status"], "measured")
                self.assertIn("duplicate_review", result["preview"])
                self.assertIn("motion_review", result["preview"])
                self.assertFalse(result["published"])
                self.assertFalse(list(root.rglob("approval.json")))
                self.assertTrue(all(not c["approved"] for c in result["preview"]["clips"]))
                methods = [c["visual_source"]["composition_method"] for c in result["preview"]["clips"]]
                self.assertEqual(methods, ["kinetic_narration", "animated_comparison" if i == 2 else "kinetic_narration"])
                self.assertTrue(all(not c["visual_source"]["editorial_quality_verified"] for c in result["preview"]["clips"]))
                plan = plan_script(title, script)
                with self.assertRaisesRegex(ValueError, "not approved"):
                    assemble_approved(plan, root, result["selected_versions"])
                if i == 0:
                    second = produce_script(title, script, root)
                    self.assertEqual(second["new_renders"], 0)
                    self.assertEqual(second["selected_versions"], result["selected_versions"])

    def test_blocked_scene_never_assembles(self):
        with tempfile.TemporaryDirectory() as temp, patch(
                "creator_studio.production.improve_clip",
                return_value={"status":"revise_input","new_renders":0,"reviews":[]}):
            result = produce_script(*TOPICS[0], temp)
            self.assertEqual(result["status"], "blocked")
            self.assertNotIn("preview_path", result)
            self.assertFalse((Path(temp)/"previews").exists())

class ReusedDuplicateAuditTests(unittest.TestCase):
    def test_decoded_repeated_clip(self):
        from creator_studio.engine import run
        from creator_studio.frame_motion import review_export_motion
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name, source in (("same", "smptebars"), ("different", "testsrc2")):
                run(["ffmpeg","-v","error","-f","lavfi","-i",f"{source}=s=360x640:r=30",
                     "-t","3","-c:v","libx264","-threads","1",str(root/(name+".mp4"))])
            (root/"concat.txt").write_text("file 'same.mp4'\nfile 'different.mp4'\nfile 'same.mp4'\n")
            run(["ffmpeg","-v","error","-f","concat","-safe","1","-i","concat.txt","-c","copy","joined.mp4"],cwd=root)
            report = review_export_motion(root/"joined.mp4", [{"duration_seconds":3}]*3, 9,
                                          audit_duplicates=True)["duplicate_review"]
            self.assertIn([0,2], [p["scene_indices"] for p in report["pairs"]])
            self.assertNotIn([0,1], [p["scene_indices"] for p in report["pairs"]])
            self.assertFalse(report["identity_verified"])


if __name__ == "__main__":
    unittest.main()
