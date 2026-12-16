"""Source-neutral preview policy: no external assets required, quality unchanged."""
import unittest
from creator_studio.editorial import require_preview_visual_milestone, assess_presentation


def report_for(topic, seconds=7.5):
    shots = [{"kind": "original_3d", "animated_3d": True,
              "query": topic, "asset_identity": f"{topic}:{i}", "duration_seconds": 4.0}
             for i in range(10)]
    motion = {"status": "sampled", "candidate_seconds": seconds,
              "candidate_screen_fraction": seconds / 40}
    return {"visual_sources": shots, "frame_motion_review": motion,
            "presentation_review": assess_presentation(shots, narration_engine="kokoro", frame_motion=motion)}


class PreviewVisualPolicyTests(unittest.TestCase):
    def test_original_only_preview_cross_topic(self):
        for topic in ("battery technology", "volcanic history", "railway travel"):
            with self.subTest(topic=topic):
                report = report_for(topic)
                self.assertIsNone(require_preview_visual_milestone(report))
                self.assertEqual(report["presentation_review"]["status"], "needs_editorial_work")

    def test_rejected_latest_motion_still_fails(self):
        for seconds in (3.0, 5.5, 0, float("nan")):
            with self.subTest(seconds=seconds):
                with self.assertRaisesRegex(ValueError, "No material decoded motion gain"):
                    require_preview_visual_milestone(report_for("technology", seconds))

    def test_unknown_external_asset_cannot_pass(self):
        report = report_for("science", 30)
        report["visual_sources"][0]["kind"] = "stock_footage"
        with self.assertRaisesRegex(ValueError, "Unverified external media"):
            require_preview_visual_milestone(report)

    def test_optional_internet_first_still_requires_external_majority(self):
        report = report_for("travel", 30)
        self.assertEqual(report["presentation_review"]["status"], "candidate_pending_human_review")
        with self.assertRaisesRegex(ValueError, "majority verified real-world media"):
            require_preview_visual_milestone(report, internet_first=True)

    def test_missing_motion_or_slide_dominance_still_fails(self):
        report = report_for("science")
        report["frame_motion_review"]["status"] = "partial_evidence"
        with self.assertRaisesRegex(ValueError, "No material decoded motion gain"):
            require_preview_visual_milestone(report)
        report = report_for("travel", 30)
        for s in report["visual_sources"][:6]:
            s["kind"] = "editorial_illustration"
        with self.assertRaisesRegex(ValueError, "60% photographic or original 3D coverage"):
            require_preview_visual_milestone(report)


if __name__ == "__main__":
    unittest.main()
