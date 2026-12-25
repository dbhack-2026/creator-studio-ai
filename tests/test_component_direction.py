"""Actual part/whole compositions, measured reveals and conservative fallback."""
import hashlib
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageChops, ImageStat
from creator_studio import component_direction as c, engine
from creator_studio.clips import _input
from creator_studio.planner import plan_script
from creator_studio.production import produce_plan
from creator_studio.visual_strategy import route
from test_measured_visual_beats import speech_fixture
from test_integrated_direction import FLAGS


def frame(path,t,size):
    raw=subprocess.run(["ffmpeg","-v","error","-ss",str(t),"-i",str(path),
                        "-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","-"],
                       check=True,capture_output=True,timeout=20).stdout
    return Image.frombytes("RGB",size,raw)


def diff(a,b,box):
    return sum(ImageStat.Stat(ImageChops.difference(a.crop(box),b.crop(box))).mean)/3


class ComponentTests(unittest.TestCase):
    def test_admission_and_fingerprint_scope(self):
        for text,items in [
            ("A report consists of a summary and an appendix.",["a summary","an appendix"]),
            ("A network consists of clients, routers, and servers.",["clients","routers","servers"]),
        ]:
            self.assertEqual(c.parse(text)["components"],items)
        for text in (
            "A system may consist of clients and servers.",
            "A system consists of either clients or servers.",
            "A system consists of clients and clients.",
            "A system consists of servers and backup servers.",
            "A system consists of two clients and servers.",
            "A system consists of clients and servers?",
            "A system consists of clients, routers, switches, and servers.",
            "A system consists of clients, routers,, and servers.",
            "A system consists of clients and servers that run code.",
            "A system consists of no clients and servers.",
            "A system consists of clients and servers. It works.",
            "A system consists of clients and servers; routers connect them.",
        ):
            with self.subTest(text=text):
                self.assertIsNone(c.parse(text))
        with self.assertRaisesRegex(ValueError,"visible ordered beats"):
            c.render(None, c.parse("A report consists of a summary and an appendix."),
                     [0.,1.,3.8], (640,360), None, 4., None, None)
        with patch.dict(os.environ,FLAGS):
            p=plan_script("Systems","A report consists of a summary and an appendix. A pump moves water.")
            q=engine.validate({**p,"direction_profile":"integrated_v1"})
            self.assertNotEqual(_input(p,"scene-01",360)[1],_input(q,"scene-01",360)[1])
            self.assertEqual(_input(p,"scene-02",360)[1],_input(q,"scene-02",360)[1])
            self.assertEqual(route(q["scenes"][0],stock_enabled=True,verifier_available=True,profile="integrated_v1"),
                             ("original_graphic","component_breakdown_preferred"))
            for changes in ({"media_strategy":"original_graphic"},{"visual_goal":"compare"},
                            {"graphic":{"motion":"rotation"}}):
                self.assertIsNone(c.plan({**q["scenes"][0],**changes},"integrated_v1"))
            with patch.dict(os.environ,{"CREATOR_CLOUD":"1"}):
                self.assertIsNone(c.plan(q["scenes"][0],"integrated_v1"))

    def test_real_landscape_and_vertical_compositions(self):
        cases=[
            ("Report","A report consists of a summary and an appendix.","landscape",(640,360),
             ["A report consists of","a summary","and an appendix."],[24000,36000,36000]),
            ("Network","A network consists of clients, routers, and servers.","vertical",(360,640),
             ["A network consists of","clients,","routers,","and servers."],[24000]*4)
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); wav=root/"voice.wav"
            speech_fixture("First heat water, then steam rises.",wav)
            audio={"file":wav.name,"sha256":hashlib.sha256(wav.read_bytes()).hexdigest()}
            with patch.dict(os.environ,{**FLAGS,"CREATOR_NARRATION_ROOT":str(root)}), \
                    patch("creator_studio.engine.speak",side_effect=AssertionError("TTS must not run")):
                for title,script,fmt,size,texts,samples in cases:
                    base=plan_script(title,script,format=fmt)
                    base["scenes"][0]["narration_asset"]={**audio,"chunks":[{"text":t,"samples":n} for t,n in zip(texts,samples)]}
                    directed=engine.validate({**base,"production_profile":"editorial_v1"})
                    work=root/title
                    before=produce_plan(base,work)
                    after=produce_plan(directed,work)
                    self.assertEqual(after["status"],"preview_ready")
                    self.assertEqual(after["new_renders"],1)
                    source=after["preview"]["clips"][0]["visual_source"]
                    self.assertEqual(source["composition_method"],"animated_component_breakdown")
                    ev=source["component_direction"]
                    self.assertTrue(ev["applied"])
                    self.assertTrue(ev["timing"]["method"].startswith("measured_"))
                    self.assertFalse(ev["physical_geometry_verified"])
                    self.assertEqual(after["direction_review"]["scenes"][0]["status"],"planned_treatment_rendered")
                    self.assertTrue(after["production_review"]["selected_scenes"][0]["component_direction"]["applied"])
                    self.assertEqual(after["production_review"]["selected_scenes"][0]["composition_measurement"]["status"],"all_reveals_detected")
                    self.assertTrue(after["production_review"]["caption_content_matches_script"])
                    self.assertEqual(produce_plan(directed,work)["new_renders"],0)
                    p=work/after["preview_path"]; old=work/before["preview_path"]
                    self.assertEqual(p.with_name("captions.srt").read_bytes(),old.with_name("captions.srt").read_bytes())
                    def audio_hash(v):
                        return engine.run(["ffmpeg","-v","error","-i",str(v),"-map","0:a:0","-c:a","pcm_s16le","-f","hash","-hash","sha256","-"])
                    self.assertEqual(audio_hash(p),audio_hash(old))
                    w,h=size
                    # The last card is absent before its spoken component and
                    # visibly present after reveal, while the first card holds.
                    late=(round(w*.55),round(h*.34),round(w*.85),round(h*.58)) if fmt=="landscape" else (round(w*.14),round(h*.52),round(w*.86),round(h*.62))
                    early=(round(w*.13),round(h*.35),round(w*.43),round(h*.57)) if fmt=="landscape" else (round(w*.14),round(h*.29),round(w*.86),round(h*.37))
                    starts=ev["timing"]["starts_seconds"]
                    a=frame(p,starts[-1]-.15,size); b=frame(p,min(3.9,starts[-1]+.4),size)
                    self.assertGreater(diff(a,b,late),5.)
                    self.assertLess(diff(a,b,early),2.)
                    engine.run(["ffmpeg","-v","error","-xerror","-i",str(p),"-f","null","-"])
                    print(title,starts,after["preview"]["quality"]["duration"],"last-card delta",round(diff(a,b,late),2),flush=True)
                # Forced renderer failure is an honest fallback, not an applied diagram.
                with patch("creator_studio.component_direction.render",side_effect=RuntimeError("fixture")):
                    failed=produce_plan(directed,root/"failed")
                self.assertEqual(failed["status"],"preview_ready")
                self.assertFalse(failed["production_review"]["selected_scenes"][0]["component_direction"]["applied"])
                self.assertEqual(failed["direction_review"]["scenes"][0]["status"],"fallback_review")
                self.assertIn({"scene_id":"scene-01","code":"component_breakdown_fallback"},failed["production_review"]["editorial_findings"])
