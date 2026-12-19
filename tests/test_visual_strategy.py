import copy
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageChops, ImageStat
from creator_studio.engine import render, run, validate
from creator_studio.clips import render_clip
from creator_studio.visual_plan import Capability
from test_scene_contract import PROJECTS


def adaptive(goal="explain_process", stock=True):
    plan = copy.deepcopy(PROJECTS[1])
    scene = plan["scenes"][0]
    scene.update(media_strategy="adaptive", visual_goal=goal)
    if goal == "compare":
        scene["graphic"]["layout"] = "comparison"
    plan["stock"] = stock
    return plan


class AdaptiveStrategyTests(unittest.TestCase):
    def test_schema_and_goal_validation(self):
        normalized = validate(adaptive())
        self.assertEqual(validate(normalized), normalized)
        self.assertEqual(normalized["scenes"][0]["query"], "dough ferments kitchen")
        for goal in ("unknown", "compare"):
            bad = adaptive()
            bad["scenes"][0]["visual_goal"] = goal
            with self.assertRaises(ValueError):
                validate(bad)
        bad = adaptive()
        bad["scenes"][0]["graphic"]["placement"] = "overlay"
        with self.assertRaises(ValueError):
            validate(bad)

    def test_offline_alternatives_actual_clip_and_no_discovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.dict(os.environ, {"CREATOR_SEMANTIC_MODEL": ""}), patch("creator_studio.engine.capabilities") as discover:
                plan = adaptive(stock=False)
                clip = render_clip(plan, root / "workspace", "explain")
                shot = clip["visual_source"]
                self.assertEqual(shot["selected_strategy"], "original_graphic")
                self.assertEqual(shot["strategy_reason"], "stock_not_enabled")
                self.assertTrue(shot["media_request_fulfilled"])
                self.assertIn("adaptive_graphic_alternative", {i["code"] for i in clip["evaluation"]["issues"]})
                result = render(adaptive(), root / "unavailable", 360)
                self.assertEqual(result["visual_sources"][0]["strategy_reason"], "semantic_model_unavailable")
                result = render(adaptive("compare"), root / "compare", 360)
                self.assertEqual(result["visual_sources"][0]["strategy_reason"], "comparison_layout_preferred")
                discover.assert_not_called()

    def test_explicit_sequence_encodes_real_motion_and_cleans_frames(self):
        from creator_studio.engine import font
        from creator_studio.motion_design import render_adaptive_graphic
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "sequence.mp4"
            method = render_adaptive_graphic(video,
                {"layout":"sequence","labels":["Mix flour", "then add water", "finally knead dough"]},
                "Mix flour then add water finally knead dough", "Bread", "explain_process",
                (640,360), font, 3.0, run)
            self.assertEqual(method, "animated_sequence")
            self.assertEqual(list(root.iterdir()), [video])
            frames = []
            for i, t in enumerate((0.4,2.8)):
                frame = root / f"frame-{i}.png"
                run(["ffmpeg","-v","error","-ss",str(t),"-i",str(video),"-frames:v","1",str(frame)])
                with Image.open(frame) as image:
                    self.assertEqual(image.size, (640,360))
                    frames.append(image.convert("RGB"))
            self.assertGreater(sum(ImageStat.Stat(ImageChops.difference(*frames)).mean), 3)

    def test_verified_still_fallback_prioritizes_motion_and_preserves_review(self):
        # Synthetic image/video fixtures exercise real codecs and routing.
        # Pixel-model acceptance is stubbed, not a claim of factual relevance.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            photo = root / "photo.png"
            video = root / "motion.mp4"
            run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=s=720x1280:r=30",
                 "-frames:v","1","-threads","1",str(photo)])
            run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=s=360x640:r=30",
                 "-t","8","-c:v","libx264","-threads","1",str(video)])
            common = {"license":"CC0","photographer":"test fixture","subject":"dough ferments kitchen"}
            still = {**common,"url":str(photo),"kind":"image","source":"fixture-still"}
            moving = {**common,"url":str(video),"kind":"video","source":"fixture-motion","duration":8}
            still_cap = Capability("local","image",lambda:[still])
            video_cap = Capability("local","video",lambda:[moving])
            with patch.dict(os.environ, {"CREATOR_SEMANTIC_MODEL":str(root), "CREATOR_LOCAL_MEDIA":str(root),
                                         "CREATOR_CLOUD":"0", "CREATOR_MOTION_SELECTION":"0"}), \
                 patch("creator_studio.engine.SemanticVerifier"), \
                 patch("creator_studio.engine.assess_editorial_image",return_value={"accepted":True}), \
                 patch("creator_studio.engine.assess_editorial_clip",return_value={"accepted":True}), \
                 patch("creator_studio.engine.capabilities",return_value=[still_cap]) as caps:
                clip = render_clip(adaptive("show_action"),root/"workspace","explain")
                shot = clip["visual_source"]
                self.assertEqual(shot["selected_strategy"],"photo_context")
                self.assertEqual(shot["kind"],"licensed_photo")
                self.assertTrue(shot["media_request_fulfilled"])
                self.assertTrue(shot["still_context_only"])
                self.assertFalse(shot["subject_motion_verified"])
                self.assertIn("adaptive_still_alternative",{x["code"] for x in clip["evaluation"]["issues"]})
                self.assertFalse(clip["evaluation"]["automatic_approval"])
                report = render(adaptive(),root/"photo-explainer",360)
                shot = report["visual_sources"][0]
                self.assertEqual(shot["selected_strategy"],"photo_explainer")
                self.assertEqual(shot["annotation_status"],"rendered")
                self.assertEqual(len(report["credits"]),1)
                self.assertEqual(shot["photo_candidates_considered"],1)
                self.assertFalse((root/"photo-explainer"/"photo-fallback-01.png").exists())
                caps.return_value = [still_cap,video_cap]
                report = render(adaptive("show_action"),root/"prefer-motion",360)
                self.assertEqual(report["visual_sources"][0]["selected_strategy"],"stock")
                self.assertEqual([c["source"] for c in report["credits"]],["fixture-motion"])
                self.assertFalse((root/"prefer-motion"/"photo-fallback-01.png").exists())
                caps.return_value = [still_cap]
                with patch("creator_studio.engine.assess_editorial_image",return_value={"accepted":False}):
                    report = render(adaptive(),root/"rejected-still",360)
                self.assertEqual(report["visual_sources"][0]["selected_strategy"],"original_graphic")
                self.assertFalse(report["credits"])
                # A small crop must never reach semantic admission.
                tiny = root/"tiny.png"
                Image.new("RGB",(80,80),"red").save(tiny)
                caps.return_value = [Capability("local","image",lambda:[{**still,"url":str(tiny)}])]
                with patch("creator_studio.engine.assess_editorial_image") as score:
                    report = render(adaptive(),root/"too-small",360)
                score.assert_not_called()
                self.assertEqual(report["visual_sources"][0]["selected_strategy"],"original_graphic")
                # Six moving candidates cannot starve the independent still budget.
                caps.return_value = [Capability("local","video",lambda:[
                    {**moving,"url":str(root/f"missing-{i}.mp4"),"source":f"missing-{i}"} for i in range(8)]),still_cap]
                report = render(adaptive("show_action"),root/"video-budget",360)
                self.assertEqual(report["visual_sources"][0]["stock_candidates_considered"],6)
                self.assertEqual(report["visual_sources"][0]["selected_strategy"],"photo_context")

    def test_actual_stock_and_overlay_and_rejection(self):
        # Locally generated synthetic video fixture, not real-world footage.
        # The score admission is stubbed to exercise decision logic; no model
        # accuracy is inferred from this test. FFmpeg renders all paths.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = root / "fixture.mp4"
            run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=s=360x640:r=30",
                 "-t","8","-c:v","libx264","-threads","1",str(fixture)])
            match = {"url": str(fixture), "kind": "video", "duration": 8, "license": "CC0",
                     "source": "local-test-fixture", "photographer": "test fixture",
                     "subject": "dough ferments kitchen"}
            cap = Capability("local", "video", lambda: [match])
            with patch.dict(os.environ, {"CREATOR_SEMANTIC_MODEL": str(root), "CREATOR_LOCAL_MEDIA": str(root),
                                         "CREATOR_CLOUD": "0", "CREATOR_MOTION_SELECTION": "0"}), \
                 patch("creator_studio.engine.SemanticVerifier"), \
                 patch("creator_studio.engine.capabilities", return_value=[cap]), \
                 patch("creator_studio.engine.assess_editorial_clip", return_value={"accepted": True}):
                a = render(adaptive("show_action"), root / "stock", 360)
                b = render(adaptive(), root / "hybrid", 360)
                self.assertEqual(a["visual_sources"][0]["selected_strategy"], "stock")
                shot = b["visual_sources"][0]
                self.assertEqual(shot["selected_strategy"], "hybrid")
                self.assertEqual(shot["annotation_status"], "rendered")
                self.assertTrue(shot["media_request_fulfilled"])
                self.assertFalse(shot["editorial_quality_verified"])
                # Compare top annotation region at same decoded time.
                images = []
                for name in ("stock", "hybrid"):
                    frame = root / (name + ".png")
                    run(["ffmpeg","-v","error","-ss","0.2","-i",str(root/name/"final.mp4"),
                         "-frames:v","1",str(frame)])
                    with Image.open(frame) as im:
                        images.append(im.convert("RGB").crop((20,64,240,140)))
                self.assertGreater(sum(ImageStat.Stat(ImageChops.difference(*images)).mean), 5)
                with patch("creator_studio.engine.draw_overlays", return_value=[]):
                    incomplete = render(adaptive(), root / "incomplete", 360)
                shot = incomplete["visual_sources"][0]
                self.assertEqual(shot["selected_strategy"], "original_graphic")
                self.assertEqual(shot["strategy_reason"], "annotations_unavailable")
                self.assertTrue(shot["media_request_fulfilled"])
                self.assertEqual(incomplete["credits"], [])
                self.assertIsNone(shot["asset_identity"])
            with patch.dict(os.environ, {"CREATOR_SEMANTIC_MODEL": str(root), "CREATOR_LOCAL_MEDIA": str(root),
                                         "CREATOR_CLOUD": "0"}), \
                 patch("creator_studio.engine.SemanticVerifier"), \
                 patch("creator_studio.engine.capabilities", return_value=[cap]), \
                 patch("creator_studio.engine.assess_editorial_clip", return_value={"accepted": False}):
                rejected = render(adaptive(), root / "rejected", 360)
                shot = rejected["visual_sources"][0]
                self.assertEqual(shot["selected_strategy"], "original_graphic")
                self.assertEqual(shot["strategy_reason"], "no_admitted_moving_media")
                self.assertEqual(shot["stock_candidates_considered"], 1)
                self.assertEqual(rejected["credits"], [])


if __name__ == "__main__":
    unittest.main()
