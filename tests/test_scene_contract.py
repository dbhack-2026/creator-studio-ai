import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from creator_studio.engine import render, validate

def project(title, subject, action, setting, narration, labels):
    return {"schema_version": 1, "title": title, "scenes": [{
        "scene_id": "explain", "subject": subject, "action": action, "setting": setting,
        "narration": narration, "media_strategy": "original_graphic",
        "graphic": {"layout": "sequence", "labels": labels}}]}

PROJECTS = [
    project("Volcanoes", "magma", "rises", "underground", "Magma rises and lava flows.", ["Magma rises", "lava flows"]),
    project("Bread making", "dough", "ferments", "kitchen", "Mix flour and let dough rise.", ["Mix flour", "dough rise"]),
    project("Bicycle brakes", "brake pads", "press rim", "workshop", "Pull the lever to press the pads.", ["Pull the lever", "press the pads"]),
]

class SceneContractTests(unittest.TestCase):
    def test_idempotent_and_dynamic(self):
        for plan in PROJECTS:
            normalized = validate(plan)
            self.assertEqual(validate(normalized), normalized)
            self.assertEqual(normalized["scenes"][0]["subject"], plan["scenes"][0]["subject"])

    def test_stock_query_and_opt_in(self):
        plan = copy.deepcopy(PROJECTS[0])
        scene = plan["scenes"][0]
        scene.pop("graphic")
        scene["media_strategy"] = "stock"
        with self.assertRaises(ValueError):
            validate(plan)
        plan["stock"] = True
        self.assertEqual(validate(plan)["scenes"][0]["query"], "magma rises underground")

    def test_reject_invalid(self):
        for change in ({"schema_version": True}, {"schema_version": 2}, {"unknown": True}, {"stock": "false"}):
            with self.assertRaises(ValueError):
                validate({**PROJECTS[0], **change})
        plan = copy.deepcopy(PROJECTS[0])
        plan["scenes"].append(copy.deepcopy(plan["scenes"][0]))
        with self.assertRaises(ValueError):
            validate(plan)

    def test_actual_three_topic_exports(self):
        # CI installs eSpeak and FFmpeg. Do not mock speech in this acceptance test.
        with tempfile.TemporaryDirectory() as tmp:
            for i, plan in enumerate(PROJECTS):
                out = Path(tmp) / str(i)
                plan = copy.deepcopy(plan)
                # Exercise two-clip assembly and explicit stock fallback on one topic.
                if i == 0:
                    stock = dict(plan["scenes"][0], scene_id="footage", media_strategy="stock")
                    stock.pop("graphic")
                    plan["scenes"].append(stock)
                    plan["stock"] = True
                with patch("creator_studio.engine.capabilities", return_value=[]):
                    result = render(plan, out, 360)
                self.assertTrue((out / "final.mp4").stat().st_size > 0)
                self.assertEqual(result["scene_contract_review"]["all_media_requests_fulfilled"], i != 0)
                self.assertFalse(result["scene_contract_review"]["semantic_fidelity_verified"])
                evidence = result["visual_sources"][0]
                self.assertEqual(evidence["scene_id"], "explain")
                self.assertEqual(evidence["requested_subject"], plan["scenes"][0]["subject"])
                self.assertGreater(evidence["duration_seconds"], 0)
                self.assertTrue((out / evidence["segment"]).is_file())
                if i == 0:
                    fallback = result["visual_sources"][1]
                    self.assertEqual(fallback["scene_id"], "footage")
                    self.assertFalse(fallback["media_request_fulfilled"])
                    self.assertEqual(fallback["kind"], "editorial_illustration")
                    self.assertGreater(fallback["start_seconds"], 0)
                    self.assertTrue((out / fallback["segment"]).is_file())

if __name__ == "__main__":
    unittest.main()
