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


if __name__ == "__main__":
    unittest.main()
