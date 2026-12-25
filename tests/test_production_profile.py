"""Single-profile actual production with local fixture assets and review receipts."""
import copy
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from creator_studio.clips import _input, assemble_approved
from creator_studio.engine import validate, run
from creator_studio.planner import plan_script
from creator_studio.production import produce_plan
from creator_studio.production_profile import EDITORIAL, DEFAULTS, caption_content_matches, review
from test_frame_motion import render_fixture
from test_integrated_direction import FLAGS
from test_measured_visual_beats import speech_fixture


class ProductionProfileTests(unittest.TestCase):
    def test_planning_defaults_and_fingerprints(self):
        with patch.dict(os.environ,FLAGS):
            script="A spoked wheel rotates in place. Pump A uses 20 watts, whereas Pump B uses 40 watts."
            bundle=plan_script("Machine",script,production_profile=EDITORIAL)
            self.assertEqual(validate(bundle),bundle)
            self.assertEqual({k:bundle[k] for k in DEFAULTS},DEFAULTS)
            self.assertFalse(bundle["stock"])
            self.assertEqual(bundle["tts"],"espeak")
            self.assertEqual(bundle["scenes"][0]["graphic"]["render_style"],"studio_3d")
            explicit=plan_script("Machine",script,direction_profile=DEFAULTS["direction_profile"])
            explicit=validate({**explicit,**DEFAULTS})
            for scene in bundle["scenes"]:
                self.assertEqual(_input(bundle,scene["scene_id"],360)[1],_input(explicit,scene["scene_id"],360)[1])
            self.assertEqual(validate({**bundle,"visual_theme":"graphite_amber"})["visual_theme"],"graphite_amber")
            for bad in ("unknown",True,{}):
                with self.assertRaises(ValueError):
                    validate({**bundle,"production_profile":bad})
            with patch.dict(os.environ,{"CREATOR_CLOUD":"1"}):
                with self.assertRaisesRegex(ValueError,"local-only"):
                    validate(bundle)

    def test_actual_unified_profile_mixed_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); assets=root/"assets"; assets.mkdir()
            for name,mode in (("weak","static"),("strong","subject")):
                raw=root/f"{name}.mp4"
                render_fixture(raw,1,mode)
                run(["ffmpeg","-v","error","-i",str(raw),"-vf","scale=640:360",
                     "-c:v","libx264","-threads","1",str(assets/f"{name}.mp4")])
            (assets/"manifest.json").write_text(json.dumps([
                {"file":f"{n}.mp4","source":f"fixture:{n}","photographer":"test fixture",
                 "license":"CC0","tags":"water flows pipe"} for n in ("weak","strong")]))
            wav=root/"voice.wav"
            speech_fixture("First heat water, then steam rises.",wav)
            audio={"file":wav.name,"sha256":hashlib.sha256(wav.read_bytes()).hexdigest()}
            def scene(sid,subject,action,setting,left,right,goal="show_action",layout="sequence"):
                narration=left+" "+right
                return {"scene_id":sid,"narration":narration,"subject":subject,"action":action,"setting":setting,
                        "media_strategy":"adaptive","visual_goal":goal,
                        "graphic":{"layout":layout,"labels":[left,right],"placement":"standalone"},
                        "narration_asset":{**audio,"chunks":[{"text":left,"samples":72000},{"text":right,"samples":24000}]}}
            plan={"schema_version":1,"title":"Water systems","format":"landscape","stock":True,"tts":"kokoro",
                  "production_profile":EDITORIAL,
                  "scenes":[scene("motion","water","flows","pipe","Water flows","through the pipe."),
                            scene("detail","pump","highlights","lab","Turning to pumps,","a close-up highlights valves."),
                            scene("causal","float","rises","tank","When water flows in,","the float rises.","explain_process"),
                            scene("chart","pump","compare","context","Pump A uses 20 watts,","whereas Pump B uses 40 watts.","compare","comparison")]}
            # Comparison labels are limited to five spoken words; keep literal.
            plan["scenes"][3]["graphic"]["labels"][1]="Pump B uses 40 watts"
            env={**FLAGS,"CREATOR_LOCAL_MEDIA":str(assets),"CREATOR_SEMANTIC_MODEL":"fixture",
                 "CREATOR_NARRATION_ROOT":str(root)}
            with patch.dict(os.environ,env),patch("creator_studio.engine.SemanticVerifier"), \
                patch("creator_studio.engine.assess_editorial_clip",return_value={"accepted":True}), \
                patch("creator_studio.engine.search_stock",return_value=[]), \
                patch("creator_studio.engine.pexels.discover",return_value=[]), \
                patch("creator_studio.engine.speak",side_effect=AssertionError("TTS must not run")):
                plan=validate(plan)
                explicit=copy.deepcopy(plan);explicit.pop("production_profile")
                for s in plan["scenes"]:
                    self.assertEqual(_input(plan,s["scene_id"],360)[1],_input(explicit,s["scene_id"],360)[1])
                report=produce_plan(plan,root/"work")
                self.assertEqual(report["status"],"preview_ready")
                preview=report["preview"]
                audit=report["production_review"]
                print("Unified:",audit["status"],[(r["scene_id"],r["composition_method"],r["motion_recovery_status"]) for r in audit["selected_scenes"]],flush=True)
                self.assertEqual(audit["status"],"editorial_review_required")
                self.assertEqual(audit["technical_findings"],[])
                self.assertTrue(audit["caption_content_matches_script"])
                self.assertFalse(audit["release_ready"])
                self.assertTrue(audit["requires_human_review"])
                self.assertEqual([r["narration_engine"] for r in audit["selected_scenes"]],["recorded"]*4)
                self.assertTrue(all(r["clip_review_status"]=="review_required" for r in audit["selected_scenes"]))
                self.assertTrue(all(r["theme_evidence"]["id"]=="midnight_teal" for r in audit["selected_scenes"]))
                self.assertTrue(audit["selected_scenes"][0]["recovered_version_selected"])
                self.assertTrue(audit["selected_scenes"][1]["pacing_applied"])
                self.assertEqual(audit["selected_scenes"][1]["incoming_transition"]["method"],"dip")
                self.assertEqual([r["composition_method"] for r in audit["selected_scenes"][2:]],
                                 ["animated_conditional_rise","animated_quantitative_comparison"])
                self.assertEqual(preview["transition_review"]["status"],"chapter_dips_rendered")
                self.assertFalse(preview["editorially_verified"])
                out=root/"work"/report["preview_path"]
                run(["ffmpeg","-v","error","-xerror","-i",str(out),"-f","null","-"])
                self.assertTrue(caption_content_matches(plan,out.with_name("captions.srt")))
                # A receipt must not credit another version or a different hash.
                tampered=copy.deepcopy(report)
                tampered["preview"]["clips"][0]["video_sha256"]="0"*64
                invalid=review(plan,tampered,out.with_name("captions.srt"))
                self.assertEqual(invalid["status"],"technical_attention_required")
                self.assertIn({"scene_id":"motion","code":"selected_clip_review_missing_or_failed"},invalid["technical_findings"])
                with self.assertRaisesRegex(ValueError,"preview-only"):
                    assemble_approved(plan,root/"work",report["selected_versions"])
                again=produce_plan(plan,root/"work")
                self.assertEqual(again["new_renders"],0)
                self.assertEqual(again["selected_versions"],report["selected_versions"])
                self.assertTrue(again["production_review"]["selected_scenes"][0]["recovered_version_selected"])
                self.assertEqual(json.loads((root/"work"/"production-plan.json").read_text()),plan)
                print("Unified preview duration",preview["quality"]["duration"],flush=True)

    def test_caption_content_and_incomplete_review(self):
        plan={"production_profile":EDITORIAL,"stock":False,"tts":"espeak",
              "scenes":[{"scene_id":"a","narration":"A literal < value."}]}
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"captions.srt"
            path.write_text("1\n00:00:00,000 --> 00:00:01,000\nA literal ‹\nvalue.\n")
            self.assertTrue(caption_content_matches(plan,path))
            path.write_text("1\n00:00:00,000 --> 00:00:01,000\nA literal value.\n")
            self.assertFalse(caption_content_matches(plan,path))
        r=review(plan,{"selected_versions":{},"scene_reports":{"a":{"new_renders":0}}})
        self.assertEqual(r["status"],"incomplete")
        self.assertEqual(r["technical_findings"],[{"scene_id":"a","code":"no_selected_clip"}])
        self.assertFalse(r["release_ready"])
