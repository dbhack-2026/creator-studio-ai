"""Explicit per-beat stock discovery; real encodes with replayed transport."""
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageChops, ImageStat
from creator_studio import commons_reference as ref
from creator_studio.engine import render, run, validate
from creator_studio.planner import explicit_shot_intent, plan_script
from test_frame_motion import render_fixture
from test_structured_footage import page_for, response, Response
from test_web_handoff import tone

CASES = [
    ("Clean energy", "Wind turbine blades rotate offshore.", "Wind turbine blades"),
    ("Geology field notes", "Basalt lava flows down the slope.", "Basalt lava"),
    ("Alpine journeys", "Mountain railway trains climb steep tracks.", "Mountain railway trains"),
]


class ShotIntentTests(unittest.TestCase):
    def test_conservative_and_per_beat(self):
        for title, script, subject in CASES:
            plan = plan_script(title, script, stock=True)
            shot = plan["scenes"][0]
            self.assertEqual(shot["subject"], subject)
            self.assertEqual(shot["narration"], script)
            self.assertEqual(validate(plan), plan)
            self.assertEqual(plan_script(title, script)["scenes"][0]["subject"], title)
            multi = plan_script(title, script + " An elevator moves through the shaft.", stock=True)
            self.assertEqual([s["subject"] for s in multi["scenes"]], [subject, "elevator"])
            self.assertEqual(multi["scenes"][1]["setting"], "through the shaft")
            self.assertEqual([s["scene_id"] for s in multi["scenes"]], ["scene-01", "scene-02"])
        for script in ("It moves through the tunnel.", "The turbine might rotate offshore.",
                       "No lava flows down the slope.", "A train does not climb steep tracks.",
                       "Does the railway cross the valley?", "First the pump moves, then the valve opens.",
                       "If the turbine rotates offshore.", "The turbine almost rotates offshore.",
                       "The turbine rotates and generates power.", "The turbine moves through.", "The turbine did rotate offshore.",
                       "An extremely long unsupported complex subject phrase travels.",
                       "A turbine moves https://example.org."):
            with self.subTest(script=script):
                self.assertIsNone(explicit_shot_intent(script))
        self.assertIsNone(explicit_shot_intent("The turbine runs."))
        self.assertEqual(explicit_shot_intent("The turbine rotates offshore."),
                         ("turbine", "rotates offshore", "context"))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_cross_topic_actual_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for i, (title, script, subject) in enumerate(CASES):
                with self.subTest(subject=subject):
                    raw = root / f"raw-{i}.mp4"
                    clip = root / f"source-{i}.mp4"
                    render_fixture(raw, i, "subject")
                    run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-vf", "scale=640:640",
                         "-c:v", "libx264", "-threads", "1", str(clip)])
                    data = clip.read_bytes()
                    page = page_for(subject, data, script)
                    url = page["imageinfo"][0]["url"]
                    with patch("creator_studio.planner.explicit_shot_intent", return_value=None):
                        before_plan = plan_script(title, script, stock=True, format="landscape")
                    after_plan = plan_script(title, script, stock=True, format="landscape")
                    before_shot, after_shot = before_plan["scenes"][0], after_plan["scenes"][0]
                    for key in ("scene_id", "narration", "graphic", "heading", "visual_goal"):
                        self.assertEqual(before_shot[key], after_shot[key])
                    def attempt(label, plan, context_ok=True):
                        queries = []
                        def transport(address, **kwargs):
                            if address == ref.API:
                                queries.append(kwargs["params"]["gsrsearch"])
                                # Same eligible provider metadata for both plans.
                                return response([page])
                            if address == url:
                                return Response(data, "video/mp4")
                            raise AssertionError("Unexpected network request")
                        env = {"CREATOR_CLOUD":"0", "CREATOR_COMMONS":"1",
                               "CREATOR_COMMONS_VERIFIED_SEARCH":"1", "CREATOR_ARCHIVE":"0",
                               "CREATOR_OPENVERSE":"0", "CREATOR_LOCAL_MEDIA":"",
                               "CREATOR_STUDIO_MEDIA":"", "CREATOR_WEB_HANDOFF":"",
                               "CREATOR_SEMANTIC_MODEL":"fixture", "CREATOR_MOTION_SELECTION":"0",
                               "CREATOR_COMMONS_LICENSE_DISCOVERY":"0",
                               "CREATOR_SCHEMATIC_3D":"0"}
                        out = root / f"{i}-{label}"
                        with patch.dict(os.environ, env), patch("creator_studio.engine.speak", tone), \
                             patch("creator_studio.engine.SemanticVerifier") as model, \
                             patch("creator_studio.engine.search_stock", return_value=[]), \
                             patch("creator_studio.engine.pexels.discover", return_value=[]), \
                             patch("creator_studio.commons.discover", return_value=[]), \
                             patch("requests.get", side_effect=transport):
                            # Deterministic decoded-pixel fixture, not actual CLIP.
                            model.return_value.score.side_effect = lambda image, text: (
                                .5 if sum(image.convert("L").histogram()[200:]) > 100
                                and (context_ok or text != script) else .1)
                            report = render(plan, out, 360)
                            if label != "before":
                                observed = [call.args[1] for call in model.return_value.score.call_args_list]
                                self.assertIn(plan["scenes"][0]["query"], observed)
                                self.assertIn(script, observed)
                        run(["ffmpeg", "-v", "error", "-xerror", "-i", str(out/"final.mp4"), "-f", "null", "-"])
                        png = out/"sample.png"
                        run(["ffmpeg", "-v", "error", "-ss", "1", "-i", str(out/"final.mp4"),
                             "-frames:v", "1", str(png)])
                        with Image.open(png) as im:
                            image = im.convert("RGB").crop((120,80,520,250))
                        return report, queries, image
                    before, bq, bframe = attempt("before", before_plan)
                    after, aq, aframe = attempt("after", after_plan)
                    rejected, _, _ = attempt("negative", after_plan, False)
                    self.assertTrue(bq[0].startswith(title))
                    self.assertTrue(aq[0].startswith(subject))
                    self.assertEqual(before["visual_sources"][0]["kind"], "original_motion_graphic")
                    self.assertEqual(after["visual_sources"][0]["kind"], "stock_footage")
                    self.assertEqual(after["visual_sources"][0]["asset_sha256"], hashlib.sha256(data).hexdigest())
                    self.assertEqual(rejected["visual_sources"][0]["kind"], "original_motion_graphic")
                    self.assertFalse(rejected["credits"])
                    self.assertAlmostEqual(before["duration"], after["duration"], delta=.1)
                    delta = sum(ImageStat.Stat(ImageChops.difference(bframe, aframe)).mean)/3
                    self.assertGreater(delta, 10)
                    motion = after["frame_motion_review"]["candidate_seconds"]
                    self.assertGreaterEqual(motion, 2.)
                    print(subject, "motion", before["frame_motion_review"]["candidate_seconds"],
                          "->", motion, "decoded frame delta", round(delta,2), flush=True)
