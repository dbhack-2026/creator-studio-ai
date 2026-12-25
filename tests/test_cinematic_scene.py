import copy
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from creator_studio.cinematic_scene import validate_direction, render
from creator_studio.engine import validate, run
from creator_studio.production import produce_plan
from creator_studio.clips import _input

DIRECTION={"model":"pipe_flow","flow_speed":1.2,"cut_fraction":.48}
PLAN={"schema_version":1,"title":"Flow scene","format":"vertical","tts":"espeak",
      "production_profile":"editorial_v1","stock":False,"scenes":[
          {"scene_id":"flow","narration":"Water moves through pipes.","subject":"water pipes",
           "action":"flowing","setting":"city","media_strategy":"cinematic_scene","cinematic_scene":DIRECTION}]}

class CinematicSceneTests(unittest.TestCase):
    def test_contract(self):
        p=validate(PLAN)
        self.assertEqual(validate(p),p)
        changed=copy.deepcopy(PLAN)
        changed["scenes"][0]["cinematic_scene"]["flow_speed"]=.8
        self.assertNotEqual(_input(p,"flow",360)[1],_input(changed,"flow",360)[1])
        for bad in ({**DIRECTION,"model":"../bad"},{**DIRECTION,"flow_speed":False},{**DIRECTION,"cut_fraction":.99},{**DIRECTION,"code":"print(1)"}):
            with self.assertRaises(ValueError): validate_direction(bad)
        with patch.dict(os.environ,{"CREATOR_CLOUD":"1"}):
            with self.assertRaises(ValueError): validate(PLAN)

    def test_missing_renderer_fails(self):
        with patch("creator_studio.cinematic_scene.shutil.which",return_value=None):
            with self.assertRaises(RuntimeError): render(Path("no.mp4"),(360,640),2,DIRECTION,run)

    def test_production_uses_animated_source_without_still_fallback(self):
        # Keep the routine CI test storage and CPU bounded. A separate real
        # Blender render is required as visual acceptance evidence.
        def fake_native(path,size,seconds,direction,runner):
            run(["ffmpeg","-y","-v","error","-f","lavfi","-i",f"testsrc2=size={size[0]}x{size[1]}:rate=30","-t",str(seconds),"-c:v","libx264","-threads","1",str(path)])
            return {"model":"pipe_flow","cut_seconds":seconds*.48,"animated_geometry":True,
                    "subject_motion_verified":False,"requires_human_review":True}
        def speech(text,path,*args,**kwargs):
            run(["ffmpeg","-v","error","-y","-f","lavfi","-i","sine=frequency=500:duration=2.4","-ar","24000",str(path)])
            return []
        with tempfile.TemporaryDirectory() as d, patch("creator_studio.engine.speak",side_effect=speech), patch("creator_studio.cinematic_scene.render",side_effect=fake_native):
            report=produce_plan(PLAN,Path(d),360)
        self.assertEqual(report["status"],"preview_ready")
        source=report["preview"]["clips"][0]["visual_source"]
        self.assertEqual(source["kind"],"original_3d")
        self.assertEqual(source["composition_method"],"full_frame_animated_3d_scene")
        self.assertFalse(report["editorially_verified"])

if __name__=="__main__": unittest.main()
