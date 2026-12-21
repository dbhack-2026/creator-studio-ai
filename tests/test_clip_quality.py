import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from creator_studio.clip_quality import assess_clip, evaluate_clip, improve_clip
from creator_studio.clips import approve_clip, _input
from creator_studio.engine import run
from test_clips import plan


class ClipQualityTests(unittest.TestCase):
    def test_black_silent_actual_encoded_video(self):
        spec, _ = _input(plan(), "plant", 360)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path = folder / "bad.mp4"
            run(["ffmpeg","-v","error","-f","lavfi","-i","color=c=black:s=360x640:r=30",
                 "-f","lavfi","-i","anullsrc=r=48000:cl=mono","-t","3","-c:v","libx264",
                 "-c:a","aac","-threads","1",str(path)])
            captions = folder / "captions.srt"
            captions.write_text("1\n00:00:00,000 --> 00:00:02,000\nPlant seeds.\n")
            record = {"resolution": 360, "media_request_fulfilled": True,
                      "visual_source": {"kind": "original_motion_graphic"}}
            result = assess_clip(path, captions, spec, record)
            codes = {i["code"] for i in result["issues"]}
            self.assertEqual(result["status"], "blocked")
            self.assertIn("mostly_black", codes)
            self.assertIn("mostly_silent", codes)
            self.assertIn("audio_unusable", codes)
            self.assertFalse(result["professional_quality_verified"])
            self.assertFalse(result["retry_same_input"])

    def test_actual_good_clip_retained_and_not_auto_approved(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = plan()
            result = improve_clip(project, tmp, "plant")
            self.assertEqual(result["status"], "operator_review")
            self.assertEqual(result["new_renders"], 1)
            version = result["selected_version"]
            self.assertFalse(result["approved"])
            folder = Path(tmp) / "clips" / "plant" / version
            self.assertTrue((folder/"evaluation.json").is_file())
            self.assertFalse((folder/"approval.json").exists())
            (folder/"evaluation.json").unlink()
            with self.assertRaisesRegex(ValueError, "evaluation is missing"):
                approve_clip(tmp, "plant", version)
            self.assertEqual(evaluate_clip(project,tmp,"plant",version)["status"],"review_required")
            retained = improve_clip(project,tmp,"plant")
            self.assertEqual(retained["selected_version"], version)
            self.assertEqual(retained["new_renders"], 0)
            approve_clip(tmp, "plant", version)
            self.assertEqual(improve_clip(project,tmp,"plant")["status"], "approved_preserved")
            changed = copy.deepcopy(project)
            changed["scenes"][0]["heading"] = "New heading"
            with self.assertRaisesRegex(ValueError, "does not match"):
                evaluate_clip(changed,tmp,"plant",version)

    def test_stock_retry_is_bounded_and_never_approved(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = plan()
            scene = project["scenes"][0]
            scene.pop("graphic")
            scene["media_strategy"] = "stock"
            project["stock"] = True
            with patch("creator_studio.engine.capabilities", return_value=[]):
                result = improve_clip(project, tmp, "plant", max_attempts=2)
            self.assertIn(result["status"], ("budget_exhausted", "no_progress"))
            self.assertLessEqual(result["new_renders"],2)
            self.assertFalse(result["approved"])
            self.assertTrue(all(r["status"]=="blocked" for r in result["reviews"]))
            self.assertTrue(all(any(i["code"]=="requested_media_missing" for i in r["issues"]) for r in result["reviews"]))
            self.assertFalse((Path(tmp)/"clips"/"harvest").exists())
            self.assertFalse(list(Path(tmp).rglob("approval.json")))


class PreferredVisualRetryTests(unittest.TestCase):
    def test_transient_worker_failure_retries_only_affected_clip(self):
        from test_schematic_motion import CASES, project
        p = project(CASES[0])
        p["scenes"][0]["graphic"].update(render_style="studio_3d", studio_model="gear_pair")
        # Inject failure at the optional native worker boundary; the real
        # 2D fallback, narration, FFmpeg, clip review and reuse run normally.
        with tempfile.TemporaryDirectory() as tmp, patch(
                "creator_studio.motion_design.render_studio", return_value=(None, "studio_render_failed")) as worker:
            first = improve_clip(p, tmp, "shot-01", max_attempts=1)
            self.assertEqual(first["new_renders"], 1)
            self.assertEqual(first["visual_retry_status"], "fallback_retained_attempt_limit")
            self.assertTrue(first["reviews"][0]["retry_preferred_visual"])
            first_version = first["selected_version"]
            folder = Path(tmp)/"clips"/"shot-01"/first_version
            self.assertTrue((folder/"final.mp4").is_file())
            second = improve_clip(p, tmp, "shot-01")
            self.assertEqual(second["new_renders"], 1)
            self.assertEqual(second["selected_version"], first_version)
            self.assertIn(second["visual_retry_status"],
                          ("fallback_retained_duplicate","fallback_retained_budget_exhausted"))
            third = improve_clip(p, tmp, "shot-01")
            self.assertEqual(third["new_renders"], 0)
            self.assertEqual(worker.call_count, 2)
            self.assertEqual(len(list((Path(tmp)/"clips"/"shot-01").iterdir())), 2)
            self.assertFalse(list(Path(tmp).rglob("approval.json")))
            self.assertFalse(third["approved"])

    def test_known_unavailable_renderer_does_not_retry(self):
        from test_schematic_motion import CASES, project
        for reason in ("studio_disabled","blender_unavailable","studio_duration_outside_budget"):
            with self.subTest(reason=reason), tempfile.TemporaryDirectory() as tmp, patch(
                    "creator_studio.motion_design.render_studio", return_value=(None, reason)) as worker:
                p=project(CASES[0])
                p["scenes"][0]["graphic"].update(render_style="studio_3d", studio_model="gear_pair")
                first=improve_clip(p,tmp,"shot-01")
                self.assertEqual(first["new_renders"],1)
                self.assertFalse(first["reviews"][0]["retry_preferred_visual"])
                self.assertEqual(improve_clip(p,tmp,"shot-01")["new_renders"],0)
                self.assertEqual(worker.call_count,1)

    def test_preferred_recovery_selected_and_approved_fallback_preserved(self):
        # Policy-only test. This models native success without claiming
        # that the test rendered native geometry.
        fallback={"version":"fallback","video_sha256":"a","approved":False,"matches_plan":True,
                  "visual_source":{"schematic_render_requested":"studio_3d","schematic_render_actual":"diagram_2d"}}
        native={"version":"native","video_sha256":"b","approved":False,"matches_plan":True,
                "visual_source":{"schematic_render_requested":"studio_3d","schematic_render_actual":"studio_3d"}}
        retry={"status":"review_required","retry_same_input":False,"retry_preferred_visual":True}
        good={"status":"review_required","retry_same_input":False,"retry_preferred_visual":False}
        with tempfile.TemporaryDirectory() as tmp, patch("creator_studio.clip_quality._input"), patch(
                "creator_studio.clip_quality.clip_status",return_value={"plant":[fallback]}), patch(
                "creator_studio.clip_quality.evaluate_clip",return_value=retry), patch(
                "creator_studio.clip_quality.render_clip",return_value={**native,"evaluation":good}) as render:
            result=improve_clip(plan(),tmp,"plant")
            self.assertEqual(result["selected_version"],"native")
            self.assertEqual(result["visual_retry_status"],"preferred_visual_recovered")
            self.assertEqual(result["new_renders"],1)
            render.assert_called_once()
        with tempfile.TemporaryDirectory() as tmp, patch("creator_studio.clip_quality._input"), patch(
                "creator_studio.clip_quality.clip_status",return_value={"plant":[fallback,native]}), patch(
                "creator_studio.clip_quality.evaluate_clip",return_value=good) as evaluate, patch(
                "creator_studio.clip_quality.render_clip") as render:
            result=improve_clip(plan(),tmp,"plant")
            self.assertEqual(result["selected_version"],"native")
            evaluate.assert_called_once_with(plan(),Path(tmp).resolve(),"plant","native",360)
            render.assert_not_called()
        with tempfile.TemporaryDirectory() as tmp, patch("creator_studio.clip_quality._input"), patch(
                "creator_studio.clip_quality.clip_status",return_value={"plant":[{**fallback,"approved":True},native]}), patch(
                "creator_studio.clip_quality.evaluate_clip",return_value=retry), patch(
                "creator_studio.clip_quality.render_clip") as render:
            result=improve_clip(plan(),tmp,"plant")
            self.assertEqual(result["status"],"approved_preserved")
            self.assertEqual(result["selected_version"],"fallback")
            render.assert_not_called()


if __name__ == "__main__":
    unittest.main()
