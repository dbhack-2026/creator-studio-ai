import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from PIL import Image

from creator_studio import generative_shot as g, ltx25_story as ltx
from creator_studio.kaggle_ltx25_prepare import plan, stage


class KagglePrepareTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.archive = self.root / "story.zip"
        self.destination = self.root / "staged"
        buf = io.BytesIO()
        Image.new("RGB", ltx.SIZE, (12, 90, 130)).save(buf, format="PNG")
        self.anchor = buf.getvalue()
        self.anchor_sha = hashlib.sha256(self.anchor).hexdigest()
        self.job = {"version": 1, "profile": ltx.PROFILE["id"], "scene_id": "second",
                    "direction_sha256": "a" * 64, "anchor_sha256": self.anchor_sha,
                    "prompt": "Continue the cinematic scene.", "seed": 43,
                    "predecessor": None, "status": "awaiting_render_and_visual_review"}
        self.job["job_sha256"] = g._digest(g._canonical(self.job))
        self.graph = ltx.graph(self.job["prompt"], 43, self.anchor_sha + ".png")
        self.write_archive()

    def write_archive(self, extra=None, graph=None):
        with zipfile.ZipFile(self.archive, "w") as z:
            z.writestr("story/shot-2/job.json", json.dumps(self.job))
            z.writestr("story/shot-2/graph.json", json.dumps(self.graph if graph is None else graph))
            z.writestr("story/shot-2/" + self.anchor_sha + ".png", self.anchor)
            z.writestr("story/private-direction.json", "{}")
            if extra:
                z.writestr(extra, "unexpected")
        self.archive_sha = hashlib.sha256(self.archive.read_bytes()).hexdigest()

    def invoke(self, **overrides):
        kwargs = dict(archive_sha=self.archive_sha, job_sha=self.job["job_sha256"],
                      anchor_sha=self.anchor_sha)
        kwargs.update(overrides)
        return stage(self.archive, "story/shot-2", self.destination, **kwargs)

    def test_only_exact_bundle_staged_and_no_overwrite(self):
        receipt = self.invoke()
        self.assertFalse(receipt["rendered"])
        self.assertEqual(len(list(self.destination.iterdir())), 3)
        self.assertEqual(ltx.load_bundle(self.destination), self.job)
        with self.assertRaises(FileExistsError):
            self.invoke()
        self.assertEqual(ltx.load_bundle(self.destination), self.job)

    def test_wrong_hash_and_graph_leave_no_output(self):
        with self.assertRaises(ValueError):
            self.invoke(archive_sha="b" * 64)
        with self.assertRaises(ValueError):
            self.invoke(job_sha="c" * 64)
        self.assertFalse(self.destination.exists())
        self.write_archive(graph={})
        with self.assertRaises(ValueError):
            self.invoke()
        self.assertFalse(self.destination.exists())

    def test_unsafe_archive_rejected(self):
        self.write_archive(extra="../escape")
        with self.assertRaises(ValueError):
            self.invoke()
        self.assertFalse(self.destination.exists())

    def test_cold_and_warm_budget(self):
        args = dict(session_started=1000, quota_observed_at=1010, now=1020,
                    remaining_seconds=900)
        cold = plan(**args, cold=True, setup_seconds=360)
        self.assertEqual(cold["required_seconds"], 867)
        self.assertEqual(cold["headroom_seconds"], 23)
        self.assertTrue(cold["fits"])
        self.assertFalse(cold["runtime_ready"])
        self.assertEqual(plan(**args, cold=False)["required_seconds"], 507)
        args["now"] = 1050
        self.assertFalse(plan(**args, cold=True, setup_seconds=360)["fits"])
        self.assertTrue(plan(**args, cold=False)["fits"])

    def test_session_cap_and_untrusted_budget_inputs(self):
        args = dict(session_started=1000, quota_observed_at=2480, now=2480,
                    remaining_seconds=10000)
        self.assertFalse(plan(**args, cold=False)["fits"])
        with self.assertRaises(ValueError):
            plan(**args, cold=True, setup_seconds=359)
        args["quota_observed_at"] = 2481
        with self.assertRaises(ValueError):
            plan(**args, cold=False)
        args["quota_observed_at"] = float("nan")
        with self.assertRaises(ValueError):
            plan(**args, cold=False)


if __name__ == "__main__":
    unittest.main()
