"""Real clip and preview encodes with bounded, replayed stock availability."""
import hashlib
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from creator_studio import commons_reference as ref
from creator_studio.clip_quality import _recoverable_stock_fallback, _recovered_visual
from creator_studio.clips import clip_status, approve_clip
from creator_studio.engine import run
from creator_studio.planner import plan_script
from creator_studio.production import produce_script
from test_frame_motion import render_fixture
from test_shot_intent import CASES
from test_structured_footage import page_for, response, Response
from test_web_handoff import tone


class StockClipRecoveryTests(unittest.TestCase):
    def test_only_recoverable_stock_fallbacks(self):
        source = {"allowed_alternative": True, "visual_goal": "show_action",
                  "strategy_reason": "admitted_still_no_moving_media"}
        self.assertTrue(_recoverable_stock_fallback(source))
        self.assertTrue(_recoverable_stock_fallback({**source, "visual_goal": "explain_process"}))
        for reason in ("stock_not_enabled", "semantic_model_unavailable", "annotations_unavailable"):
            self.assertFalse(_recoverable_stock_fallback({**source, "strategy_reason": reason}))
        self.assertFalse(_recoverable_stock_fallback({**source, "visual_goal": "compare"}))
        self.assertFalse(_recoverable_stock_fallback({**source, "allowed_alternative": False}))
        moving = {"kind": "stock_footage", "strategy_reason": "admitted_moving_media"}
        self.assertFalse(_recovered_visual(source, moving))
        self.assertTrue(_recovered_visual(source, {**moving, "semantic_evidence": {"accepted": True}}))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_cross_topic_production_recovery(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for i, (title, script, subject) in enumerate(CASES):
                with self.subTest(subject=subject):
                    raw, clip = root / f"raw-{i}.mp4", root / f"source-{i}.mp4"
                    render_fixture(raw, i, "subject")
                    run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-vf", "scale=640:640",
                         "-c:v", "libx264", "-threads", "1", str(clip)])
                    data = clip.read_bytes()
                    page = page_for(subject, data, script)
                    url = page["imageinfo"][0]["url"]
                    plan = plan_script(title, script, stock=True, format="landscape")
                    scene_id = plan["scenes"][0]["scene_id"]
                    env = {"CREATOR_CLOUD":"0", "CREATOR_COMMONS":"1",
                           "CREATOR_COMMONS_VERIFIED_SEARCH":"1", "CREATOR_ARCHIVE":"0",
                           "CREATOR_OPENVERSE":"0", "CREATOR_LOCAL_MEDIA":"",
                           "CREATOR_STUDIO_MEDIA":"", "CREATOR_WEB_HANDOFF":"",
                           "CREATOR_SEMANTIC_MODEL":"fixture", "CREATOR_MOTION_SELECTION":"0",
                           "CREATOR_COMMONS_LICENSE_DISCOVERY":"0", "CREATOR_SCHEMATIC_3D":"0"}
                    def attempt(label, available):
                        out = root / f"{i}-{label}"
                        queries = []
                        def transport(address, **kwargs):
                            if address == ref.API:
                                queries.append(kwargs["params"]["gsrsearch"])
                                return response([page] if available and len(queries) > 2 else [])
                            if address == url:
                                return Response(data, "video/mp4")
                            raise AssertionError("Unexpected network request")
                        with patch.dict(os.environ, env), patch("creator_studio.engine.speak", tone), \
                             patch("creator_studio.engine.SemanticVerifier") as model, \
                             patch("creator_studio.engine.search_stock", return_value=[]), \
                             patch("creator_studio.engine.pexels.discover", return_value=[]), \
                             patch("creator_studio.commons.discover", return_value=[]), \
                             patch("requests.get", side_effect=transport):
                            model.return_value.score.side_effect = lambda image, text: (
                                .5 if sum(image.convert("L").histogram()[200:]) > 100 else .1)
                            def produce():
                                return produce_script(title, script, out, stock=True, format="landscape")
                            result = produce()
                            versions = clip_status(plan, out)[scene_id]
                            calls = len(queries)
                            if label != "before":
                                again = produce()
                                self.assertEqual(again["new_renders"], 0)
                                if available:
                                    self.assertEqual(again["selected_versions"], result["selected_versions"])
                                else:
                                    self.assertEqual(again["preview"]["clips"][0]["video_sha256"],
                                                     result["preview"]["clips"][0]["video_sha256"])
                                self.assertEqual(len(queries), calls)
                                self.assertFalse(list(out.rglob("approval.json")))
                                self.assertTrue(all(not v["approved"] for v in versions))
                            self.assertEqual(result["status"], "preview_ready")
                            self.assertFalse(result["published"])
                            self.assertFalse(result["editorially_verified"])
                            run(["ffmpeg","-v","error","-xerror","-i",str(out/result["preview_path"]),"-f","null","-"])
                        return result, versions, calls
                    with patch("creator_studio.clip_quality._recoverable_stock_fallback", return_value=False):
                        before, bv, bq = attempt("before", True)
                    # An already approved fallback is not silently refreshed even
                    # after upgrading to the new retry policy.
                    if i == 0:
                        old = root / f"{i}-before"
                        version = before["selected_versions"][scene_id]
                        approve_clip(old, scene_id, version)
                        with patch("creator_studio.clip_quality.render_clip") as render:
                            approved = produce_script(title, script, old, stock=True, format="landscape")
                            self.assertEqual(approved["selected_versions"][scene_id], version)
                            self.assertEqual(approved["scene_reports"][scene_id]["status"], "approved_preserved")
                            render.assert_not_called()
                    after, av, aq = attempt("after", True)
                    self.assertEqual((len(bv), len(av)), (1, 2))
                    self.assertEqual((bq, aq), (2, 3))
                    self.assertEqual(before["new_renders"], 1)
                    self.assertEqual(after["new_renders"], 2)
                    self.assertEqual(after["scene_reports"][scene_id]["visual_retry_status"], "preferred_visual_recovered")
                    self.assertEqual({v["visual_source"]["kind"] for v in av}, {"original_motion_graphic", "stock_footage"})
                    selected = after["preview"]["clips"][0]["visual_source"]
                    self.assertEqual(selected["kind"], "stock_footage")
                    self.assertEqual(selected["asset_sha256"], hashlib.sha256(data).hexdigest())
                    self.assertTrue(selected["semantic_evidence"]["accepted"])
                    bmotion = before["preview"]["motion_review"]["candidate_seconds"]
                    amotion = after["preview"]["motion_review"]["candidate_seconds"]
                    self.assertGreater(amotion, bmotion)
                    print(subject, "motion", bmotion, "->", amotion, "search calls", bq, "->", aq, flush=True)
                    if i == 0:
                        exhausted, ev, eq = attempt("exhausted", False)
                        self.assertEqual(len(ev), 2)
                        self.assertEqual(eq, 4)
                        self.assertIn(exhausted["scene_reports"][scene_id]["visual_retry_status"],
                                      ("fallback_retained_budget_exhausted", "fallback_retained_duplicate"))
                        self.assertEqual(exhausted["preview"]["clips"][0]["visual_source"]["kind"], "original_motion_graphic")
