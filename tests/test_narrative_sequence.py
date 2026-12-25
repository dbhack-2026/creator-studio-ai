"""Actual role-specific opening/closing emphasis and immutable version reuse."""
import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from creator_studio import engine
from creator_studio.clips import _input,approve_clip
from creator_studio.narrative_sequence import OPENING,CLOSING,roles
from creator_studio.planner import plan_script
from creator_studio.production import produce_plan
from test_integrated_direction import FLAGS
from test_measured_visual_beats import speech_fixture


class NarrativeSequenceTests(unittest.TestCase):
    def test_explicit_roles_only_at_project_bookends(self):
        with patch.dict(os.environ,FLAGS):
            p=plan_script("Water","Why does water move through pipes? Why does air move? Remember that pressure drives water flow.",production_profile="editorial_v1")
            self.assertEqual(roles(p),{"scene-01":OPENING,"scene-03":CLOSING})
            self.assertEqual(roles({**p,"scenes":[p["scenes"][1]]}),{})
            self.assertEqual(roles({**p,"scenes":list(reversed(p["scenes"]))}),{})
            plain=plan_script("Water","Water moves through pipes. Air moves through chambers.",production_profile="editorial_v1")
            self.assertEqual(roles(plain),{})

    def test_actual_opening_and_closing_variants(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,FLAGS):
            root=Path(tmp); wav=root/"voice.wav"
            speech_fixture("First heat water, then steam rises.",wav)
            audio={"file":wav.name,"sha256":hashlib.sha256(wav.read_bytes()).hexdigest()}
            script="Why does water move through pipes? A report consists of a summary and an appendix. Remember that pressure drives water flow."
            for fmt in ("landscape","vertical"):
                with self.subTest(fmt=fmt):
                    plan=plan_script("Systems",script,format=fmt,production_profile="editorial_v1")
                    for scene in plan["scenes"]:
                        scene["narration_asset"]=audio
                    plan=engine.validate(plan)
                    base={k:v for k,v in plan.items() if k!="production_profile"}
                    for scene in plan["scenes"]:
                        self.assertEqual(_input(base,scene["scene_id"],360)[1],_input(plan,scene["scene_id"],360)[1])
                    work=root/fmt
                    with patch.dict(os.environ,{"CREATOR_NARRATION_ROOT":str(root)}),patch("creator_studio.engine.speak",side_effect=AssertionError("TTS must not run")):
                        before=produce_plan(base,work)
                        self.assertEqual(before["status"],"preview_ready")
                        for sid in ("scene-01","scene-03"):
                            m=before["scene_reports"][sid]["reviews"][-1]["measurements"]["narrative"]
                            self.assertEqual(m["status"],"measured")
                            self.assertLessEqual(m["marker_fraction"],.20)
                        after=produce_plan(plan,work)
                        self.assertEqual(after["status"],"preview_ready")
                        rows=after["production_review"]["selected_scenes"]
                        print(fmt,[(r["bookend_direction"],r["narrative_measurement"]) for r in rows],flush=True)
                        self.assertEqual(after["new_renders"],2)
                        self.assertEqual(after["selected_versions"]["scene-02"],before["selected_versions"]["scene-02"])
                        self.assertEqual([rows[i]["layout_variant"] for i in (0,2)],[OPENING,CLOSING])
                        self.assertTrue(all(rows[i]["narrative_measurement"]["marker_detected"] for i in (0,2)))
                        self.assertEqual(after["production_review"]["narrative_review"]["measured_bookend_count"],2)
                        self.assertTrue(after["production_review"]["caption_content_matches_script"])
                        self.assertFalse(after["production_review"]["release_ready"])
                        again=produce_plan(plan,work)
                        self.assertEqual(again["new_renders"],0)
                        self.assertEqual(again["selected_versions"],after["selected_versions"])
                        self.assertTrue(all(again["scene_reports"][sid]["bookend_direction"]["status"]=="improved_cached" for sid in ("scene-01","scene-03")))
                        without=produce_plan(base,work)
                        self.assertEqual(without["selected_versions"],before["selected_versions"])
                        engine.run(["ffmpeg","-v","error","-xerror","-i",str(work/after["preview_path"]),"-f","null","-"])
                        if fmt=="landscape":
                            approve_clip(work,"scene-01",before["selected_versions"]["scene-01"])
                            approved=produce_plan(plan,work)
                            self.assertEqual(approved["scene_reports"]["scene-01"]["bookend_direction"]["status"],"approved_preserved")
                            self.assertEqual(approved["selected_versions"]["scene-01"],before["selected_versions"]["scene-01"])

    def test_failed_bookend_worker_reserved_and_stock_review_only(self):
        from creator_studio.narrative_sequence import refine_bookend
        baseline={"version":"a"*32,"input_sha256":"b"*64,"video_sha256":"c"*64,
                  "captions_sha256":"d"*64,"clean_video_sha256":"e"*64}
        review={**baseline,"status":"review_required","measurements":{"audio":{"passes":True},
                  "narrative":{"status":"measured","role":OPENING,"marker_fraction":0.}}}
        report={"selected_version":baseline["version"],"approved":False,"new_renders":0,"reviews":[review]}
        with tempfile.TemporaryDirectory() as tmp,patch("creator_studio.clips._checked",return_value=(Path(tmp),baseline)), \
                patch("creator_studio.clips._input",return_value=({},baseline["input_sha256"])), \
                patch("creator_studio.clips.clip_status",return_value={"shot":[baseline]}), \
                patch("creator_studio.clips.render_clip",side_effect=RuntimeError("fixture")) as worker:
            args=(Path(tmp),"shot",report,360,OPENING)
            self.assertEqual(refine_bookend({"stock":True},*args)["bookend_direction"]["status"],"stock_project_review_only")
            self.assertEqual(refine_bookend({"stock":False},*args)["bookend_direction"]["status"],"variant_render_failed")
            self.assertEqual(refine_bookend({"stock":False},*args)["bookend_direction"]["status"],"attempt_budget_exhausted")
            self.assertEqual(worker.call_count,1)
