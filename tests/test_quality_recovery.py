"""Actual decoded stock-motion recovery and bounded immutable selection."""
import copy
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from creator_studio.clips import _input, approve_clip, clip_status
from creator_studio.engine import run, validate
from creator_studio.production import produce_plan
from creator_studio.quality_recovery import MOTION_RECOVERY, motion_fraction
from test_frame_motion import render_fixture
from test_integrated_direction import FLAGS
from test_measured_visual_beats import speech_fixture


class MotionRecoveryTests(unittest.TestCase):
    def test_actual_motion_recovery_and_no_regeneration_of_other_clip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); assets=root/"assets";assets.mkdir()
            # Existing controlled visual fixtures. Stretch the square test
            # pattern to the output aspect ratio so decoded samples preserve
            # the same localized movement geometry.
            for name,mode in (("weak","static"),("strong","subject")):
                raw=root/f"{name}.mp4"
                render_fixture(raw,1,mode)
                run(["ffmpeg","-v","error","-i",str(raw),"-vf","scale=640:360",
                     "-c:v","libx264","-threads","1",str(assets/f"{name}.mp4")])
            entries=[{"file":f"{name}.mp4","source":f"fixture:{name}","photographer":"test fixture",
                      "license":"CC0","tags":"water flows pipe"} for name in ("weak","strong")]
            (assets/"manifest.json").write_text(json.dumps(entries))
            wav=root/"voice.wav"
            speech_fixture("First heat water, then steam rises.",wav)
            audio={"file":wav.name,"sha256":hashlib.sha256(wav.read_bytes()).hexdigest()}
            plan={"schema_version":1,"title":"Water system","format":"landscape","stock":True,"tts":"kokoro",
                  "scenes":[{"scene_id":"moving","narration":"Water flows through the pipe.",
                             "subject":"water","action":"flows","setting":"pipe","media_strategy":"adaptive",
                             "visual_goal":"show_action","graphic":{"layout":"sequence","labels":["Water flows","through the pipe"],"placement":"standalone"},
                             "narration_asset":audio},
                            {"scene_id":"chart","narration":"Pump A uses 20 watts, whereas Pump B uses 40 watts.",
                             "subject":"pump","action":"compare","setting":"context","media_strategy":"original_graphic",
                             "graphic":{"layout":"comparison","labels":["Pump A uses 20 watts","Pump B uses 40 watts"],"placement":"standalone"},
                             "narration_asset":audio}]}
            env={**FLAGS,"CREATOR_LOCAL_MEDIA":str(assets),"CREATOR_SEMANTIC_MODEL":"fixture",
                 "CREATOR_NARRATION_ROOT":str(root)}
            with patch.dict(os.environ,env),patch("creator_studio.engine.SemanticVerifier"), \
                patch("creator_studio.engine.assess_editorial_clip",return_value={"accepted":True}), \
                patch("creator_studio.engine.search_stock",return_value=[]), \
                patch("creator_studio.engine.pexels.discover",return_value=[]), \
                patch("creator_studio.engine.speak",side_effect=AssertionError("TTS must not run")):
                plan=validate(plan)
                styled=validate({**plan,"quality_profile":MOTION_RECOVERY})
                self.assertEqual(validate(styled),styled)
                self.assertEqual(_input(plan,"moving",360)[1],_input(styled,"moving",360)[1])
                with patch.dict(os.environ,{"CREATOR_CLOUD":"1"}):
                    with self.assertRaisesRegex(ValueError,"local-only"):
                        validate(styled)
                before=produce_plan(plan,root/"work")
                self.assertEqual(before["status"],"preview_ready")
                self.assertEqual(before["preview"]["clips"][0]["visual_source"]["asset_identity"],"fixture:weak")
                after=produce_plan(styled,root/"work")
                self.assertEqual(after["status"],"preview_ready")
                evidence=after["scene_reports"]["moving"]["motion_recovery"]
                print("Recovery:",evidence,flush=True)
                self.assertEqual(evidence["status"],"improved_rendered")
                self.assertEqual(after["new_renders"],1)
                self.assertEqual(after["selected_versions"]["chart"],before["selected_versions"]["chart"])
                self.assertEqual(after["preview"]["clips"][0]["visual_source"]["asset_identity"],"fixture:strong")
                self.assertGreaterEqual(evidence["candidate_fraction"]-evidence["baseline_fraction"],.25)
                self.assertFalse(after["editorially_verified"])
                a,b=root/"work"/before["preview_path"],root/"work"/after["preview_path"]
                self.assertEqual((a.parent/"captions.srt").read_bytes(),(b.parent/"captions.srt").read_bytes())
                run(["ffmpeg","-v","error","-xerror","-i",str(b),"-f","null","-"])
                again=produce_plan(styled,root/"work")
                self.assertEqual(again["new_renders"],0)
                self.assertEqual(again["selected_versions"],after["selected_versions"])
                self.assertEqual(again["scene_reports"]["moving"]["motion_recovery"]["status"],"improved_cached")
                self.assertEqual(len(clip_status(styled,root/"work")["moving"]),2)
                # Turning off selection policy or approving the old version
                # preserves the original, not the automatically tried asset.
                without=produce_plan(plan,root/"work")
                self.assertEqual(without["selected_versions"],before["selected_versions"])
                approve_clip(root/"work","moving",before["selected_versions"]["moving"])
                approved=produce_plan(styled,root/"work")
                self.assertEqual(approved["scene_reports"]["moving"]["motion_recovery"]["status"],"approved_preserved")
                self.assertEqual(approved["selected_versions"],before["selected_versions"])
                self.assertEqual(approved["new_renders"],0)
                # No moving alternate: actual render of adaptive fallback
                # must not be selected in place of admitted footage.
                (assets/"manifest.json").write_text(json.dumps(entries[:1]))
                single=validate({**styled,"scenes":[styled["scenes"][0]]})
                retained=produce_plan(single,root/"exhausted")
                self.assertEqual(retained["status"],"preview_ready")
                self.assertEqual(retained["new_renders"],2)
                self.assertEqual(retained["scene_reports"]["moving"]["motion_recovery"]["status"],"candidate_not_admitted")
                self.assertEqual(retained["preview"]["clips"][0]["visual_source"]["asset_identity"],"fixture:weak")
                repeated=produce_plan(single,root/"exhausted")
                self.assertEqual(repeated["new_renders"],0)
                self.assertEqual(repeated["selected_versions"],retained["selected_versions"])

    def test_motion_evidence_not_invented(self):
        r={"measurements":{"export":{"duration":4.},"motion":{"status":"sampled","sample_count":8,
                           "sampled_seconds":3.5,"candidate_seconds":2.5}}}
        self.assertEqual(motion_fraction(r),.625)
        for value in (None,float("nan"),True,5.):
            bad=copy.deepcopy(r)
            bad["measurements"]["motion"]["candidate_seconds"]=value
            self.assertIsNone(motion_fraction(bad))
        r["measurements"]["motion"]["sampled_seconds"]=1.
        self.assertIsNone(motion_fraction(r))

    def test_failed_worker_consumes_attempt_budget(self):
        from creator_studio.quality_recovery import refine_motion
        baseline={"version":"a"*32,"visual_source":{"kind":"stock_footage",
                  "asset_identity":"fixture:a","semantic_evidence":{"accepted":True}},
                  "media_request_fulfilled":True}
        review={"version":baseline["version"],"status":"review_required","measurements":{
            "export":{"duration":4.},"motion":{"status":"sampled","sample_count":8,
            "sampled_seconds":3.5,"candidate_seconds":0.},"audio":{"passes":True}}}
        report={"selected_version":baseline["version"],"approved":False,"reviews":[review],"new_renders":0}
        with tempfile.TemporaryDirectory() as tmp,patch("creator_studio.clips._checked",return_value=(Path(tmp),baseline)), \
             patch("creator_studio.clips._input",return_value=({},"b"*64)), \
             patch("creator_studio.clips.clip_status",return_value={"shot":[baseline]}), \
             patch("creator_studio.clips.render_clip",side_effect=RuntimeError("test worker failure")) as worker:
            args=({"stock":True,"quality_profile":MOTION_RECOVERY},Path(tmp),"shot",report,set(),360)
            first=refine_motion(*args)
            second=refine_motion(*args)
            self.assertEqual(first["motion_recovery"]["status"],"replacement_render_failed")
            self.assertEqual(second["motion_recovery"]["status"],"attempt_budget_exhausted")
            self.assertEqual(worker.call_count,1)
            self.assertEqual(second["selected_version"],baseline["version"])
