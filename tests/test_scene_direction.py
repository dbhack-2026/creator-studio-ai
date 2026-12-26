import copy
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from creator_studio.scene_direction import prepare, requests, compile
from creator_studio.visual_asset import stage
from creator_studio.production import produce_plan
from creator_studio.engine import run


class SceneDirectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        env = patch.dict(os.environ, {"CREATOR_CLOUD": "0", "CREATOR_VISUAL_ROOT": str(self.root/"assets")})
        env.start()
        self.addCleanup(env.stop)
        self.direction = {"version":1, "title":"The paper cycle", "format":"vertical",
                          "style":"Warm industrial documentary", "scenes":[]}
        self.bindings = []
        for sid, subject, intent, color in [("pulp","Pulp vat","process",(40,80,100)),("sheet","Paper sheet","payoff",(100,70,40))]:
            self.direction["scenes"].append(dict(scene_id=sid,narration=f"{subject} moves.",subject=subject,
                action="moving",setting="paper mill",intent=intent,visual_beat=f"Show {subject}",motion_intent="Localized movement",seconds=2.4))
            im=Image.new("RGB",(360,640),color)
            for x in range(30,330,11):
                im.paste((150,120,80),(x,140,x+4,380))
            b=io.BytesIO();im.save(b,format="PNG");ref=stage(b.getvalue())
            motion=dict(effect="layered_scene",source=ref,detail_source=None,actors=[],wide={"focus":[.5,.5],"zoom":1,"end_zoom":1.04},
                detail={"focus":[.5,.5],"zoom":1},cut_fraction=.5,flow=None,single_shot=True,
                environment={"wide":[{"kind":"advected_water","polygon":[[.2,.25],[.8,.25],[.8,.6],[.2,.6]],
                                      "direction":[1,0],"speed":1,"strength":.8}],"detail":[]})
            self.bindings.append(dict(scene_id=sid,visual_asset={**ref,"motion":motion}))

    def test_requests_and_order(self):
        r=requests(self.direction)
        self.assertFalse(r["automatic_generation"])
        self.assertTrue(all("Warm industrial documentary" in a["image_brief"] for a in r["asset_requests"]))
        plan=compile(self.direction,self.bindings[::-1])
        self.assertEqual([a["scene_id"] for a in plan["scenes"]],["pulp","sheet"])
        self.assertTrue(all(a["visual_asset"]["motion"]["single_shot"] for a in plan["scenes"]))

    def test_rejects_missing_duplicate_or_static_binding(self):
        for bindings in (self.bindings[:1], [self.bindings[0],self.bindings[0]],
                         [self.bindings[0],{**self.bindings[0],"scene_id":"sheet"}]):
            with self.assertRaises(ValueError): compile(self.direction,bindings)
        bad=copy.deepcopy(self.bindings);bad[0]["visual_asset"].pop("motion")
        with self.assertRaises(ValueError): compile(self.direction,bad)
        bad=copy.deepcopy(self.bindings);bad[0]["visual_asset"]["motion"]["environment"]["wide"]=[]
        with self.assertRaises(ValueError): compile(self.direction,bad)
        bad=copy.deepcopy(self.direction);bad["scenes"][0]["seconds"]=13
        with self.assertRaises(ValueError): prepare(bad)
        with patch.dict(os.environ,{"CREATOR_CLOUD":"1"}):
            with self.assertRaises(ValueError): prepare(self.direction)

    def test_two_distinct_rendered_shots(self):
        def speech(text,path,*a,**kw):
            run(["ffmpeg","-v","error","-y","-f","lavfi","-i","sine=frequency=500:duration=2.4","-ar","24000",str(path)])
            return []
        plan=compile(self.direction,self.bindings)
        plan["tts"]="espeak"  # Mock the engine speech call without importing Kokoro.
        with patch("creator_studio.engine.speak",side_effect=speech):
            result=produce_plan(plan,self.root/"production",360)
        self.assertEqual(result["status"],"preview_ready")
        clips=result["preview"]["clips"]
        self.assertEqual(len(clips),2)
        self.assertEqual(result["preview"]["assembly"],"frame_locked_v1")
        clock=result["preview"]["frame_locked_assembly"]["clock"]
        self.assertEqual(clock["frames"]*1600,clock["audio_samples"])
        self.assertTrue(clock["video_packet_clock_verified"])
        for clip in clips:
            s=clip["visual_source"]; m=s["provided_visual"]["motion"]
            self.assertTrue(m["single_shot"])
            self.assertIsNone(m["cut_seconds"])
            self.assertNotIn("authored_cut_seconds",s)
            self.assertEqual(m["environment_effects"]["wide"],["advected_water"])
        self.assertFalse(result["editorially_verified"])
