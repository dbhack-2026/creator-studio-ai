"""Actual adjacent generic composition variation and immutable selection."""
import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from creator_studio import engine
from creator_studio.clips import _input, approve_clip, clip_status
from creator_studio.layout_diversity import VARIANT
from creator_studio.planner import plan_script
from creator_studio.production import produce_plan
from test_measured_visual_beats import speech_fixture
from test_integrated_direction import FLAGS


class LayoutDiversityTests(unittest.TestCase):
    def test_actual_variation_and_reuse(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,FLAGS):
            root=Path(tmp); wav=root/"voice.wav"
            speech_fixture("First heat water, then steam rises.",wav)
            audio={"file":wav.name,"sha256":hashlib.sha256(wav.read_bytes()).hexdigest()}
            script="Water moves through the pipe. Air flows into the chamber. Pressure changes inside the tank."
            for fmt in ("landscape","vertical"):
                with self.subTest(fmt=fmt):
                    styled=plan_script("Systems",script,format=fmt,production_profile="editorial_v1")
                    for scene in styled["scenes"]:
                        scene["narration_asset"]=audio
                    styled=engine.validate(styled)
                    base={k:v for k,v in styled.items() if k!="production_profile"}
                    for scene in styled["scenes"]:
                        self.assertEqual(_input(base,scene["scene_id"],360)[1],_input(styled,scene["scene_id"],360)[1])
                    work=root/fmt
                    with patch.dict(os.environ,{"CREATOR_NARRATION_ROOT":str(root)}),patch("creator_studio.engine.speak",side_effect=AssertionError("TTS must not run")):
                        before=produce_plan(base,work)
                        self.assertEqual(before["status"],"preview_ready")
                        m=[r["reviews"][-1]["measurements"]["layout"] for r in before["scene_reports"].values()]
                        self.assertEqual([x["layout"] for x in m],["centered_statement"]*3)
                        print(fmt,"baseline",m,flush=True)
                        after=produce_plan(styled,work)
                        self.assertEqual(after["status"],"preview_ready")
                        rows=after["production_review"]["selected_scenes"]
                        print(fmt,"selected",[(r["layout_measurement"],r["layout_recovery"]) for r in rows],flush=True)
                        self.assertEqual(after["new_renders"],1)
                        self.assertEqual(after["selected_versions"]["scene-01"],before["selected_versions"]["scene-01"])
                        self.assertEqual(after["selected_versions"]["scene-03"],before["selected_versions"]["scene-03"])
                        self.assertEqual(rows[1]["layout_recovery"]["status"],"improved_rendered")
                        self.assertEqual(rows[1]["layout_measurement"]["layout"],VARIANT)
                        self.assertEqual(after["production_review"]["layout_review"]["similar_pair_count"],0)
                        self.assertFalse(after["production_review"]["release_ready"])
                        again=produce_plan(styled,work)
                        self.assertEqual(again["new_renders"],0)
                        self.assertEqual(again["selected_versions"],after["selected_versions"])
                        self.assertEqual(again["scene_reports"]["scene-02"]["layout_recovery"]["status"],"improved_cached")
                        without=produce_plan(base,work)
                        self.assertEqual(without["selected_versions"],before["selected_versions"])
                        self.assertEqual(len(clip_status(styled,work)["scene-02"]),2)
                        engine.run(["ffmpeg","-v","error","-xerror","-i",str(work/after["preview_path"]),"-f","null","-"])
                        if fmt=="landscape":
                            approve_clip(work,"scene-02",before["selected_versions"]["scene-02"])
                            approved=produce_plan(styled,work)
                            self.assertEqual(approved["scene_reports"]["scene-02"]["layout_recovery"]["status"],"approved_repeat_preserved")
                            self.assertEqual(approved["selected_versions"]["scene-02"],before["selected_versions"]["scene-02"])
                            self.assertEqual(approved["scene_reports"]["scene-02"]["new_renders"],0)

    def test_failure_reserved_and_stock_review_only(self):
        from creator_studio.layout_diversity import refine_layout
        a={"version":"a"*32,"input_sha256":"b"*64,"video_sha256":"c"*64,
           "captions_sha256":"d"*64,"clean_video_sha256":"e"*64}
        b={**a,"version":"f"*32}
        def report(record):
            return {"selected_version":record["version"],"approved":False,"new_renders":0,
                    "reviews":[{**record,"status":"review_required","measurements":{"audio":{"passes":True},
                                "layout":{"status":"measured","layout":"centered_statement","focal_x":.5}}}]}
        previous=("first",report(a)); current=report(b)
        with tempfile.TemporaryDirectory() as tmp,patch("creator_studio.clips._checked",side_effect=[(Path(tmp),b),(Path(tmp),a)]*2), \
                patch("creator_studio.clips._input",return_value=({},b["input_sha256"])), \
                patch("creator_studio.clips.clip_status",return_value={"second":[b]}), \
                patch("creator_studio.clips.render_clip",side_effect=RuntimeError("fixture")) as worker:
            args=(Path(tmp),"second",current,previous,360)
            self.assertEqual(refine_layout({"stock":True},*args)["layout_recovery"]["status"],"stock_project_review_only")
            self.assertEqual(refine_layout({"stock":False},*args)["layout_recovery"]["status"],"variant_render_failed")
            self.assertEqual(refine_layout({"stock":False},*args)["layout_recovery"]["status"],"attempt_budget_exhausted")
            self.assertEqual(worker.call_count,1)
