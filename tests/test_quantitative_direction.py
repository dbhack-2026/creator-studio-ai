"""Actual comparison-chart integration through script-to-preview production."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
from creator_studio import quantitative_direction as q
from creator_studio.clips import _input
from creator_studio.engine import run
from creator_studio.planner import plan_script
from creator_studio.production import produce_script
from test_measured_visual_beats import speech_fixture


def bar_widths(video, at, size):
    w,h=size
    raw=subprocess.run(["ffmpeg","-v","error","-ss",str(at),"-i",str(video),"-frames:v","1",
                        "-f","rawvideo","-pix_fmt","rgb24","-"],check=True,capture_output=True,timeout=20).stdout
    im=Image.frombytes("RGB",size,raw)
    widths=[]
    for i in range(2):
        y=round(h*(.32+.21*i))+max(8,round(min(size)*.062))//2
        n=0
        for x in range(round(w*.10),round(w*.90)):
            r,g,b=im.getpixel((x,y))
            if g>175 and b>150 and r<140 and g-r>55:
                n+=1
        widths.append(n)
    return widths


class QuantitativeDirectionTests(unittest.TestCase):
    def test_conservative_narration_binding(self):
        p=q.parse("Pump A uses 20 watts, whereas Pump B uses 40 watts.")
        self.assertEqual([r["value"] for r in p["rows"]],[20,40])
        self.assertEqual(p["rows"][0]["label"],"Pump A uses")
        self.assertTrue(p["zero_origin"])
        self.assertEqual(p["claim_verification"],"unverified")
        self.assertEqual(q.parse("Tank A holds 0 liters versus Tank B holds 2.5 liters.")["scale_max"],2.5)
        self.assertEqual(q.parse("A stores 20% whereas B stores 20%.")["scale_max"],20.)
        for text in (
            "Pump A uses 20 watts whereas Pump B uses 40 kilowatts.",
            "Pump A uses about 20 watts whereas Pump B uses 40 watts.",
            "Pump A uses 20 watts whereas Pump B generates 40 watts.",
            "Pump A does not use 20 watts whereas Pump B uses 40 watts.",
            "Pump A uses 20 to 30 watts whereas Pump B uses 40 watts.",
            "Pump A uses 20 watts whereas Pump A uses 40 watts.",
            "Tank A holds 0 liters versus Tank B holds 0 liters.",
            "A stores 120% whereas B stores 20%.",
            "A stores -10% whereas B stores 20%.",
            "A stores 10% whereas B stores 20% whereas C stores 30%.",
            "Pump A uses 20 watts whereas Pump B uses 40 watts daily.",
            "Pump A and B uses 20 watts whereas Pump C uses 40 watts.",
        ):
            with self.subTest(text=text):
                self.assertIsNone(q.parse(text))

    def test_fingerprint_only_changes_eligible_clip(self):
        plan=plan_script("Pumps","Pump A uses 20 watts whereas Pump B uses 40 watts. Power matters in this design.")
        with patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_QUANT_COMPARE":"0"}):
            old=[_input(plan,s["scene_id"],360)[1] for s in plan["scenes"]]
        with patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_QUANT_COMPARE":"1"}):
            new=[_input(plan,s["scene_id"],360)[1] for s in plan["scenes"]]
        self.assertNotEqual(old[0],new[0])
        self.assertEqual(old[1:],new[1:])
        with patch.dict(os.environ,{"CREATOR_CLOUD":"1","CREATOR_QUANT_COMPARE":"1"}):
            self.assertIsNone(q.plan(plan["scenes"][0]))

    def test_actual_script_to_preview_ratios_and_fallback(self):
        topics=(
            ("Pumps","Pump A uses 20 watts, whereas Pump B uses 40 watts.","landscape",(640,360),.5),
            ("Tanks","Tank A holds 12.5 liters, versus Tank B holds 50 liters.","vertical",(360,640),.25),
        )
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for title,script,fmt,size,ratio in topics:
                outputs={}
                for mode in ("baseline","chart","failure") if title=="Pumps" else ("baseline","chart"):
                    work=root/f"{title}-{mode}"
                    env={"CREATOR_CLOUD":"0","CREATOR_QUANT_COMPARE":"0" if mode=="baseline" else "1",
                         "CREATOR_MEASURED_BEATS":"0","CREATOR_LOCAL_MUSIC":""}
                    with patch.dict(os.environ,env),patch("creator_studio.engine.speak",speech_fixture):
                        if mode=="failure":
                            with patch("creator_studio.quantitative_direction.render",side_effect=RuntimeError("fixture")):
                                report=produce_script(title,script,work,format=fmt)
                        else:
                            report=produce_script(title,script,work,format=fmt)
                    self.assertEqual(report["status"],"preview_ready")
                    self.assertEqual(report["new_renders"],1)
                    export=report["preview"]
                    self.assertFalse(export["editorially_verified"])
                    source=export["clips"][0]["visual_source"]
                    if mode=="chart":
                        self.assertEqual(source["composition_method"],"animated_quantitative_comparison")
                        evidence=source["quantitative_direction"]
                        self.assertTrue(evidence["applied"])
                        self.assertEqual(evidence["timing"]["starts_seconds"],[0.,3.])
                        self.assertEqual(evidence["claim_verification"],"unverified")
                        self.assertEqual(source["graphic_beat_schedule"]["starts_seconds"],[0.,3.])
                    else:
                        self.assertEqual(source["composition_method"],"animated_comparison")
                        if mode=="failure":
                            self.assertFalse(source["quantitative_direction"]["applied"])
                    self.assertEqual(export["caption_audit"]["status"],"measured")
                    path=work/report["preview_path"]
                    run(["ffmpeg","-v","error","-xerror","-i",str(path),"-f","null","-"])
                    audio=run(["ffmpeg","-v","error","-i",str(path),"-map","0:a:0","-c:a","pcm_s16le",
                               "-f","hash","-hash","sha256","-"])
                    outputs[mode]=(path,audio,path.with_name("captions.srt").read_bytes(),export["quality"]["duration"])
                    self.assertFalse(list(work.rglob("quant-compare-*")))
                baseline,chart=outputs["baseline"],outputs["chart"]
                before=bar_widths(chart[0],2.5,size)
                after=bar_widths(chart[0],3.75,size)
                print(title,"decoded bar widths",before,"->",after,flush=True)
                max_width=round(size[0]*.90)-round(size[0]*.10)
                self.assertAlmostEqual(before[0],ratio*max_width,delta=5)
                self.assertLessEqual(before[1],2)
                self.assertAlmostEqual(after[0],ratio*max_width,delta=5)
                self.assertAlmostEqual(after[1],max_width,delta=5)
                old=bar_widths(baseline[0],3.75,size)
                self.assertLess(old[1],max_width*.8)
                if "failure" in outputs:
                    def frame_hash(video):
                        return run(["ffmpeg","-v","error","-ss","3.75","-i",str(video),"-frames:v","1",
                                    "-an","-f","hash","-hash","sha256","-"])
                    self.assertEqual(frame_hash(outputs["failure"][0]),frame_hash(baseline[0]))
                for output in list(outputs.values())[1:]:
                    self.assertEqual(output[1],baseline[1])
                    self.assertEqual(output[2],baseline[2])
                    self.assertAlmostEqual(output[3],baseline[3],delta=.05)
