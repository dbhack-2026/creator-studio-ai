"""Decoded chart and schematic geometry checks plus actual selective repair."""
import copy
import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from creator_studio import engine, quantitative_direction as q, causal_direction as c
from creator_studio.composition_review import assess, QUANT_METHOD, CAUSAL_METHOD
from creator_studio.motion_design import _fit
from creator_studio.planner import plan_script
from creator_studio.production import produce_plan
from test_measured_visual_beats import speech_fixture
from test_integrated_direction import FLAGS


class CompositionGeometryTests(unittest.TestCase):
    def test_actual_bad_bar_and_wrong_state_repaired(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,FLAGS):
            root=Path(tmp); wav=root/"voice.wav"
            speech_fixture("First heat water, then steam rises.",wav)
            audio={"file":wav.name,"sha256":hashlib.sha256(wav.read_bytes()).hexdigest()}
            script="Pump A uses 20 watts, whereas Pump B uses 40 watts. When water flows in, the float rises. Air moves across the surface."
            styled=plan_script("Systems",script,format="landscape",production_profile="editorial_v1")
            for scene in styled["scenes"]:
                text=scene["narration"]
                scene["narration_asset"]=dict(audio)
                if ", " in text:
                    left,right=text.split(", ",1)
                    scene["narration_asset"]["chunks"]=[{"text":left+",","samples":72000},{"text":right,"samples":24000}]
            styled=engine.validate(styled)
            base={k:v for k,v in styled.items() if k!="production_profile"}
            real_chart=q.render; real_state=c.render
            def wrong_bar(path,direction,*args,**kw):
                bad=copy.deepcopy(direction)
                bad["rows"][0]["value"]=30. # Expected 20, actual bar drawn to 75%.
                return real_chart(path,bad,*args,**kw)
            def wrong_state(path,direction,*args,**kw):
                bad={**direction,"mode":"fall"} # Renderer claims rise, actual body falls.
                real_state(path,bad,*args,**kw)
                return "animated_conditional_rise"
            with patch.dict(os.environ,{"CREATOR_NARRATION_ROOT":str(root)}),patch("creator_studio.engine.speak",side_effect=AssertionError("TTS must not run")):
                work=root/"work"
                with patch.object(q,"render",side_effect=wrong_bar),patch.object(c,"render",side_effect=wrong_state):
                    before=produce_plan(base,work)
                self.assertEqual(before["status"],"preview_ready")
                m=[before["scene_reports"][sid]["reviews"][-1]["measurements"]["composition"] for sid in ("scene-01","scene-02")]
                print("Faulty decoded evidence",m,flush=True)
                self.assertEqual([r["method"] for r in m],[QUANT_METHOD,CAUSAL_METHOD])
                self.assertEqual([r["status"] for r in m],["missing_reveal_candidate"]*2)
                self.assertAlmostEqual(m[0]["beats"][0]["observed_fraction"],.75,delta=.04)
                self.assertEqual(m[0]["detected_count"],1)
                self.assertGreater(m[1]["beats"][0]["observed_delta_pixels"],0)
                after=produce_plan(styled,work)
                self.assertEqual(after["status"],"preview_ready")
                self.assertEqual(after["new_renders"],2)
                self.assertEqual(after["selected_versions"]["scene-03"],before["selected_versions"]["scene-03"])
                for sid in ("scene-01","scene-02"):
                    self.assertEqual(after["scene_reports"][sid]["composition_recovery"]["status"],"improved_rendered")
                measurements=[r["composition_measurement"] for r in after["production_review"]["selected_scenes"][:2]]
                print("Repaired decoded evidence",measurements,flush=True)
                self.assertEqual([r["status"] for r in measurements],["all_reveals_detected"]*2)
                self.assertAlmostEqual(measurements[0]["beats"][0]["observed_fraction"],.5,delta=.04)
                self.assertLess(measurements[1]["beats"][0]["observed_delta_pixels"],0)
                self.assertFalse(after["production_review"]["release_ready"])
                again=produce_plan(styled,work)
                self.assertEqual(again["new_renders"],0)
                self.assertEqual(again["selected_versions"],after["selected_versions"])
                self.assertTrue(all(again["scene_reports"][sid]["composition_recovery"]["status"]=="improved_cached" for sid in ("scene-01","scene-02")))
                engine.run(["ffmpeg","-v","error","-xerror","-i",str(work/after["preview_path"]),"-f","null","-"])

    def test_portrait_zero_bar_and_all_state_modes_in_actual_frames(self):
        cases=[
            (q,"Tank A holds 0 liters versus Tank B holds 50 liters.","animated_quantitative_comparison","quantitative"),
            (c,"When the air heats up, the balloon expands.","animated_conditional_expansion","causal"),
            (c,"When the metal cools, the rod contracts.","animated_conditional_contraction","causal"),
            (c,"When water flows in, the float rises.","animated_conditional_rise","causal"),
            (c,"When pressure drops, the piston falls.","animated_conditional_fall","causal")]
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,FLAGS):
            for i,(module,script,method,kind) in enumerate(cases):
                with self.subTest(script=script):
                    plan=plan_script("Systems",script,format="vertical",direction_profile="integrated_v1")
                    plan["visual_theme"]="graphite_amber"
                    expected=module.plan(plan["scenes"][0],"integrated_v1")
                    self.assertIsNotNone(expected)
                    path=Path(tmp)/f"{i}.mp4"
                    module.render(path,expected,[0.,2.],(360,640),engine.font,4.,engine.run,_fit,theme="graphite_amber")
                    record={"clean_video_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"visual_source":{
                        "composition_method":method,kind+"_direction":{**expected,"applied":True,"timing":{"starts_seconds":[0.,2.]}}}}
                    m=assess(path,plan,record,4.)
                    print("Portrait",method,m,flush=True)
                    self.assertEqual(m["status"],"all_reveals_detected")
                    self.assertEqual(m["expected_count"],m["detected_count"])
                    if kind=="quantitative":
                        self.assertLessEqual(m["beats"][0]["observed_fraction"],.03)
                        self.assertGreater(m["beats"][0]["track_fraction"],.88)
                    record["visual_source"][kind+"_direction"]["timing"]["starts_seconds"]=[0.,3.8]
                    self.assertEqual(assess(path,plan,record,4.)["status"],"unavailable")
