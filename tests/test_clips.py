import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from creator_studio.clips import approve_clip, assemble_approved, render_clip, clip_status, _input


def plan():
    return {"schema_version": 1, "title": "Growing herbs", "scenes": [
        {"scene_id": "plant", "subject": "basil", "action": "grows", "setting": "garden",
         "narration": "Plant seeds then water soil.", "media_strategy": "original_graphic",
         "graphic": {"layout": "sequence", "labels": ["Plant seeds", "water soil"]}},
        {"scene_id": "harvest", "subject": "basil", "action": "harvest", "setting": "garden",
         "narration": "Pick leaves and wash gently.", "media_strategy": "original_graphic",
         "graphic": {"layout": "sequence", "labels": ["Pick leaves", "wash gently"]}}
    ]}


class ClipTests(unittest.TestCase):
    def test_fingerprint_is_independent_of_other_scenes_order(self):
        original = plan()
        changed = copy.deepcopy(original)
        changed["scenes"][1]["heading"] = "Harvest"
        changed["scenes"].reverse()
        self.assertEqual(_input(original, "plant", 360)[1], _input(changed, "plant", 360)[1])
        self.assertNotEqual(_input(original, "harvest", 360)[1], _input(changed, "harvest", 360)[1])
        self.assertNotEqual(_input(original, "plant", 360)[1], _input(original, "plant", 720)[1])

    def test_real_clips_revision_and_assembly(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            original = plan()
            a = render_clip(original, root, "plant")
            b = render_clip(original, root, "harvest")
            versions = {"plant": a["version"], "harvest": b["version"]}
            with self.assertRaisesRegex(ValueError, "not approved"):
                assemble_approved(original, root, versions)
            approve_clip(root, "plant", a["version"])
            approve_clip(root, "harvest", b["version"])
            self.assertTrue(clip_status(original, root)["plant"][0]["approved"])
            first = assemble_approved(original, root, versions)
            self.assertEqual([c["scene_id"] for c in first["clips"]], ["plant", "harvest"])
            self.assertFalse(first["editorially_verified"])
            self.assertEqual(first["assembly"], "stream_copy")
            first_file = root / "exports" / first["export_id"] / "final.mp4"
            self.assertTrue(first_file.is_file())
            changed = copy.deepcopy(original)
            changed["scenes"][1]["narration"] = "Pick fresh leaves and wash gently."
            changed["scenes"][1]["graphic"]["labels"][0] = "Pick fresh leaves"
            with self.assertRaisesRegex(ValueError, "stale"):
                assemble_approved(changed, root, versions)
            self.assertFalse(clip_status(changed, root)["harvest"][0]["matches_plan"])
            new_b = render_clip(changed, root, "harvest")
            self.assertNotEqual(new_b["version"], b["version"])
            self.assertTrue((root / "clips" / "harvest" / b["version"] / "final.mp4").is_file())
            approve_clip(root, "harvest", new_b["version"])
            changed["scenes"].reverse()
            second = assemble_approved(changed, root, {**versions, "harvest": new_b["version"]})
            self.assertEqual([c["scene_id"] for c in second["clips"]], ["harvest", "plant"])
            self.assertEqual(second["clips"][1]["video_sha256"], a["video_sha256"])
            self.assertEqual(second["clips"][1]["version"], a["version"])
            self.assertGreater(second["clips"][1]["start_seconds"], 0)
            self.assertTrue(first_file.is_file())
            final = root / "exports" / second["export_id"]
            self.assertIn("Pick fresh leaves", (final / "captions.srt").read_text())
            self.assertIn("Plant seeds", (final / "captions.srt").read_text())
            self.assertEqual(len(list((root / "clips" / "plant").iterdir())), 1)
            # A modification invalidates approval without altering other versions.
            with (root / "clips" / "plant" / a["version"] / "final.mp4").open("ab") as f:
                f.write(b"tampered")
            with self.assertRaisesRegex(ValueError, "content changed"):
                assemble_approved(original, root, versions)

    def test_stock_fallback_not_approved_and_cloud_blocked(self):
        with tempfile.TemporaryDirectory() as temp:
            project = plan()
            s = project["scenes"][0]
            s.pop("graphic")
            s["media_strategy"] = "stock"
            project["stock"] = True
            with patch("creator_studio.engine.capabilities", return_value=[]):
                clip = render_clip(project, temp, "plant")
            self.assertFalse(clip["media_request_fulfilled"])
            with self.assertRaisesRegex(ValueError, "not fulfilled"):
                approve_clip(temp, "plant", clip["version"])
            with patch("creator_studio.clips.cloud_mode", return_value=True):
                with self.assertRaisesRegex(ValueError, "local-only"):
                    render_clip(project, temp, "plant")


if __name__ == "__main__":
    unittest.main()
