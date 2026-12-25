"""Actual missing-reveal injection, bounded repair and version preservation."""
import hashlib
import copy
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from creator_studio import component_direction, engine
from creator_studio.clips import _input, approve_clip, clip_status
from creator_studio.planner import plan_script
from creator_studio.production import produce_plan
from test_measured_visual_beats import speech_fixture
from test_integrated_direction import FLAGS


class CompositionRecoveryTests(unittest.TestCase):
    def test_recover_actual_frozen_component_from_clean_plate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); wav=root/"voice.wav"
            speech_fixture("First heat water, then steam rises.",wav)
            audio={"file":wav.name,"sha256":hashlib.sha256(wav.read_bytes()).hexdigest()}
            script="A report consists of a summary and an appendix. Air moves across the surface."
            plain=plan_script("Report",script,format="landscape",direction_profile="integrated_v1")
            p=plain["scenes"][0];p["narration_asset"]={**audio,"chunks":[
                {"text":"A report consists of","samples":24000},
                {"text":"a summary","samples":36000},
                {"text":"and an appendix.","samples":36000}]}
            plain["scenes"][1]["narration_asset"]=audio
            styled=engine.validate({**plain,"production_profile":"editorial_v1"})
            # The baseline uses the exact same production rendering settings,
            # but not the selection policy marker.
            base={k:v for k,v in styled.items() if k!="production_profile"}
            self.assertEqual(_input(base,"scene-01",360)[1],_input(styled,"scene-01",360)[1])
            real=component_direction.render
            def freeze_last(path,direction,starts,size,font,seconds,run,fit,**kw):
                real(path,direction,starts,size,font,seconds,run,fit,**kw)
                frozen=Path(path).with_name("frozen.mp4")
                # Encode a real faulty output: first reveal works, second is
                # frozen out. The renderer still claims to have applied both.
                run(["ffmpeg","-v","error","-y","-i",str(path),"-vf",
                     f"trim=duration={starts[-1]-.24:.6f},tpad=stop_mode=clone:stop_duration=2",
                     "-t",str(seconds),"-c:v","libx264","-threads","1",str(frozen)])
                frozen.replace(path)
                return "animated_component_breakdown"
            env={**FLAGS,"CREATOR_NARRATION_ROOT":str(root)}
            work=root/"work"
            with patch.dict(os.environ,env),patch("creator_studio.engine.speak",side_effect=AssertionError("TTS must not run")):
                with patch("creator_studio.component_direction.render",side_effect=freeze_last):
                    before=produce_plan(base,work)
                self.assertEqual(before["status"],"preview_ready")
                first=before["scene_reports"]["scene-01"]["reviews"][-1]
                self.assertEqual(first["measurements"]["composition"]["status"],"missing_reveal_candidate")
                self.assertEqual(first["measurements"]["composition"]["detected_count"],1)
                self.assertEqual(first["measurements"]["composition"]["expected_count"],2)
                print("Baseline",first["measurements"]["composition"],flush=True)
                self.assertIn("component_reveal_missing_candidate",[i["code"] for i in first["issues"]])
                after=produce_plan(styled,work)
                self.assertEqual(after["status"],"preview_ready")
                self.assertEqual(after["new_renders"],1)
                self.assertEqual(after["selected_versions"]["scene-02"],before["selected_versions"]["scene-02"])
                ev=after["scene_reports"]["scene-01"]["composition_recovery"]
                print("Repair",ev,flush=True)
                self.assertEqual(ev["status"],"improved_rendered")
                self.assertEqual(ev["candidate_detected"],2)
                self.assertEqual(after["production_review"]["selected_scenes"][0]["composition_measurement"]["status"],"all_reveals_detected")
                from creator_studio.production_profile import review
                tampered=copy.deepcopy(after)
                tampered["preview"]["clips"][0]["clean_video_sha256"]="0"*64
                self.assertIn({"scene_id":"scene-01","code":"selected_clip_review_missing_or_failed"},
                              review(styled,tampered,(work/after["preview_path"]).with_name("captions.srt"))["technical_findings"])
                self.assertFalse(after["production_review"]["release_ready"])
                again=produce_plan(styled,work)
                self.assertEqual(again["new_renders"],0)
                self.assertEqual(again["selected_versions"],after["selected_versions"])
                self.assertEqual(again["scene_reports"]["scene-01"]["composition_recovery"]["status"],"improved_cached")
                without=produce_plan(base,work)
                self.assertEqual(without["selected_versions"],before["selected_versions"])
                approve_clip(work,"scene-01",before["selected_versions"]["scene-01"])
                approved=produce_plan(styled,work)
                self.assertEqual(approved["scene_reports"]["scene-01"]["composition_recovery"]["status"],"approved_preserved")
                self.assertEqual(approved["selected_versions"],before["selected_versions"])
                self.assertEqual(approved["new_renders"],0)
                self.assertEqual(len(clip_status(styled,work)["scene-01"]),2)
                engine.run(["ffmpeg","-v","error","-xerror","-i",str(work/after["preview_path"]),"-f","null","-"])

    def test_failed_worker_is_reserved_once(self):
        from creator_studio.composition_recovery import refine_composition
        baseline={"version":"a"*32,"input_sha256":"b"*64,"video_sha256":"c"*64,
                  "captions_sha256":"d"*64,"clean_video_sha256":"e"*64}
        review={**baseline,"status":"review_required","measurements":{"audio":{"passes":True},
                "composition":{"status":"missing_reveal_candidate","expected_count":2,"detected_count":1}}}
        report={"selected_version":baseline["version"],"approved":False,"new_renders":0,"reviews":[review]}
        with tempfile.TemporaryDirectory() as tmp,patch("creator_studio.clips._checked",return_value=(Path(tmp),baseline)), \
                patch("creator_studio.clips._input",return_value=({},baseline["input_sha256"])), \
                patch("creator_studio.clips.clip_status",return_value={"shot":[baseline]}), \
                patch("creator_studio.clips.render_clip",side_effect=RuntimeError("fixture")) as worker:
            args=({},Path(tmp),"shot",report,360)
            self.assertEqual(refine_composition(*args)["composition_recovery"]["status"],"replacement_render_failed")
            self.assertEqual(refine_composition(*args)["composition_recovery"]["status"],"attempt_budget_exhausted")
            self.assertEqual(worker.call_count,1)
