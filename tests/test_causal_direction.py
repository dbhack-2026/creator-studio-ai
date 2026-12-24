"""Decoded conditional state animation, tested on unrelated topics."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
from creator_studio import causal_direction as c, speech_beats
from creator_studio.clips import _input
from creator_studio.engine import run
from creator_studio.planner import plan_script
from creator_studio.production import produce_script
from test_measured_visual_beats import speech_fixture


def body(video, at, size):
    w,h=size
    raw=subprocess.run(["ffmpeg","-v","error","-ss",str(at),"-i",str(video),
                        "-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","-"],
                       check=True,capture_output=True,timeout=20).stdout
    im=Image.frombytes("RGB",size,raw)
    points=[]
    for y in range(round(h*.25),round(h*.63)):
        for x in range(round(w*.25),round(w*.75)):
            r,g,b=im.getpixel((x,y))
            if g>175 and b>150 and r<140 and g-r>55:
                points.append((x,y))
    if not points:
        return (0,0)
    xs,ys=zip(*points)
    return max(xs)-min(xs)+1,(max(ys)+min(ys))/2


class CausalDirectionTests(unittest.TestCase):
    def test_literal_condition_and_direction(self):
        cases=(("When the air heats up, the balloon expands.","expansion"),
               ("When the metal cools, the rod contracts.","contraction"),
               ("When water flows in, the float rises.","rise"),
               ("When pressure drops, the piston falls.","fall"))
        for narration,mode in cases:
            d=c.parse(narration)
            self.assertEqual(d["mode"],mode)
            self.assertEqual(" ".join(d["phrases"]),narration)
            self.assertEqual(d["claim_verification"],"unverified")
            self.assertFalse(d["physical_simulation"])
            with patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_CAUSAL_DIRECTION":"1"}):
                self.assertEqual(speech_beats.plan_beats(narration),d["phrases"])
        for narration in ("The balloon expands when air heats.",
                          "When air heats, the balloon might expand.",
                          "When air heats, the balloon does not expand.",
                          "When air heats or cools, the balloon expands.",
                          "When air heats, the balloon expands by 10 percent.",
                          "When air heats, the balloon expands and rises.",
                          "When air heats,the balloon expands.",
                          "When air heats, the balloon expands?",
                          "When air heats, the balloon expands; the rod falls."):
            with self.subTest(narration=narration):
                self.assertIsNone(c.parse(narration))

    def test_profile_only_changes_eligible_inputs(self):
        script="When the air heats up, the balloon expands. Air matters in this example."
        with patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_CAUSAL_DIRECTION":"0","CREATOR_MEASURED_BEATS":"0"}):
            plan=plan_script("Balloon",script)
            old=[_input(plan,s["scene_id"],360)[1] for s in plan["scenes"]]
        with patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_CAUSAL_DIRECTION":"1","CREATOR_MEASURED_BEATS":"0"}):
            new=[_input(plan,s["scene_id"],360)[1] for s in plan["scenes"]]
            self.assertIsNone(c.plan({**plan["scenes"][0],"media_strategy":"original_graphic"}))
            self.assertIsNone(c.plan({**plan["scenes"][0],"graphic":{"motion":"rotation"}}))
        self.assertNotEqual(old[0],new[0])
        self.assertEqual(old[1:],new[1:])
        with patch.dict(os.environ,{"CREATOR_CLOUD":"1","CREATOR_CAUSAL_DIRECTION":"1"}):
            self.assertIsNone(c.plan(plan["scenes"][0]))

    def test_actual_decoded_change_and_failure_fallback(self):
        topics=(
            ("Balloon","When the air heats up, the balloon expands.","expansion","landscape",(640,360)),
            ("Metal","When the metal cools, the rod contracts.","contraction","vertical",(360,640)),
            ("Float","When water flows in, the float rises.","rise","vertical",(360,640)),
            ("Piston","When pressure drops, the piston falls.","fall","landscape",(640,360)),
        )
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for title,script,action,fmt,size in topics:
                outputs={}
                for mode in ("baseline","state","failure") if title=="Balloon" else ("baseline","state"):
                    work=root/f"{title}-{mode}"
                    env={"CREATOR_CLOUD":"0","CREATOR_CAUSAL_DIRECTION":"0" if mode=="baseline" else "1",
                         "CREATOR_MEASURED_BEATS":"0","CREATOR_LOCAL_MUSIC":"",
                         "CREATOR_QUANT_COMPARE":"0"}
                    with patch.dict(os.environ,env),patch("creator_studio.engine.speak",speech_fixture):
                        if mode=="failure":
                            with patch("creator_studio.causal_direction.render",side_effect=RuntimeError("fixture")):
                                report=produce_script(title,script,work,format=fmt)
                        else:
                            report=produce_script(title,script,work,format=fmt)
                    self.assertEqual(report["status"],"preview_ready")
                    self.assertEqual(report["new_renders"],1)
                    export=report["preview"]
                    self.assertFalse(export["editorially_verified"])
                    self.assertEqual(export["caption_audit"]["status"],"measured")
                    source=export["clips"][0]["visual_source"]
                    if mode=="state":
                        self.assertEqual(source["composition_method"],"animated_conditional_"+action)
                        d=source["causal_direction"]
                        self.assertTrue(d["applied"])
                        self.assertEqual(d["timing"]["starts_seconds"],[0.,3.])
                        self.assertFalse(d["physical_simulation"])
                    else:
                        self.assertEqual(source["composition_method"],"kinetic_narration")
                        if mode=="failure":
                            self.assertFalse(source["causal_direction"]["applied"])
                    path=work/report["preview_path"]
                    run(["ffmpeg","-v","error","-xerror","-i",str(path),"-f","null","-"])
                    audio=run(["ffmpeg","-v","error","-i",str(path),"-map","0:a:0","-c:a","pcm_s16le",
                               "-f","hash","-hash","sha256","-"])
                    outputs[mode]=(path,audio,path.with_name("captions.srt").read_bytes(),export["quality"]["duration"])
                    self.assertFalse(list(work.rglob("causal-state-*")))
                before=body(outputs["state"][0],2.5,size)
                after=body(outputs["state"][0],3.8,size)
                print(title,"body width and center Y",before,"->",after,flush=True)
                self.assertGreater(before[0],40)
                self.assertGreater(after[0],40)
                if action=="expansion":
                    self.assertGreater(after[0]-before[0],24)
                    self.assertAlmostEqual(before[1],after[1],delta=3)
                elif action=="contraction":
                    self.assertGreater(before[0]-after[0],24)
                    self.assertAlmostEqual(before[1],after[1],delta=3)
                elif action=="rise":
                    self.assertGreater(before[1]-after[1],size[1]*.10)
                    self.assertAlmostEqual(before[0],after[0],delta=4)
                else:
                    self.assertGreater(after[1]-before[1],size[1]*.10)
                    self.assertAlmostEqual(before[0],after[0],delta=4)
                baseline=outputs["baseline"]
                for output in list(outputs.values())[1:]:
                    self.assertEqual(output[1],baseline[1])
                    self.assertEqual(output[2],baseline[2])
                    self.assertAlmostEqual(output[3],baseline[3],delta=.05)
                if "failure" in outputs:
                    def frame_hash(video):
                        return run(["ffmpeg","-v","error","-ss","3.75","-i",str(video),
                                    "-frames:v","1","-an","-f","hash","-hash","sha256","-"])
                    self.assertEqual(frame_hash(outputs["failure"][0]),frame_hash(baseline[0]))
