"""Regression tests for the actual API/MCP worker route."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from creator_studio import jobs
from creator_studio.engine import validate
from creator_studio.production_job import render_job
from creator_studio.planner import plan_script


class ProductionJobTests(unittest.TestCase):
    def setUp(self):
        self.plan = plan_script("Road safety", "Look both ways before crossing. Wait for traffic to stop.",
                                production_profile="editorial_v1")
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def fake_output(self, spec, root, resolution, *, original_score):
        self.assertEqual(resolution, 1080)
        self.assertFalse(original_score)
        self.assertEqual(spec["production_profile"], "editorial_v1")
        preview = root / "previews" / "test"
        preview.mkdir(parents=True)
        (preview / "final.mp4").write_bytes(b"video")
        (preview / "captions.srt").write_text("captions")
        return {"status":"preview_ready","preview":{"video":"final.mp4","captions":"captions.srt"},
                "preview_path":"previews/test/final.mp4","selected_versions":{"s":"v"},
                "production_review":{"requires_human_review":True}}

    def test_worker_exposes_editorial_preview(self):
        with patch("creator_studio.production_job.produce_plan", side_effect=self.fake_output):
            jobs._worker("test", self.root, self.plan)
        status = json.loads((self.root / "status.json").read_text())
        self.assertEqual(status["state"], "completed")
        self.assertEqual(status["result"]["production_profile"], "editorial_v1")
        self.assertFalse(status["result"]["editorially_verified"])
        self.assertEqual((self.root / "final.mp4").read_bytes(), b"video")
        self.assertEqual((self.root / "captions.srt").read_text(), "captions")

    def test_worker_does_not_expose_blocked_production(self):
        with patch("creator_studio.production_job.produce_plan", return_value={"status":"blocked"}):
            jobs._worker("test", self.root, self.plan)
        self.assertEqual(json.loads((self.root / "status.json").read_text())["state"], "failed")
        self.assertFalse((self.root / "final.mp4").exists())

    def test_legacy_render_is_unchanged(self):
        spec = validate({"title":"Other topic","scenes":[{"narration":"A different job."}]})
        with patch("creator_studio.production_job.render", return_value={"video":"legacy"}) as legacy:
            self.assertEqual(render_job(spec,self.root), {"video":"legacy"})
        legacy.assert_called_once_with(spec,self.root)

    def test_outside_workspace_refused(self):
        outside = self.root / "outside.mp4"
        outside.write_bytes(b"data")
        (self.root / "production").mkdir()
        with patch("creator_studio.production_job.produce_plan", return_value={
            "status":"preview_ready","preview_path":"../outside.mp4"}):
            with self.assertRaisesRegex(RuntimeError, "outside workspace"):
                render_job(self.plan,self.root)
        self.assertFalse((self.root / "final.mp4").exists())

    def test_new_topic_fixture_valid(self):
        plan = validate(json.loads(Path("examples/infrastructure-pilot.json").read_text()))
        self.assertEqual(len(plan["scenes"]),7)
        self.assertTrue(plan["stock"])
        self.assertEqual(plan["tts"],"kokoro")
        self.assertEqual(validate(plan),plan)


if __name__ == "__main__":
    unittest.main()
