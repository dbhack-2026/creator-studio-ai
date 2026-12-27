import copy
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw
from creator_studio.video_asset import stage,load,validate_asset
from creator_studio.engine import validate,run
from creator_studio.scene_direction import compile, requests
from creator_studio.production import produce_plan

class NativeVideoTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        env=patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_VIDEO_ROOT":str(self.root/"assets")})
        env.start();self.addCleanup(env.stop)
        # Actual decoded moving stimulus; NOT a production-quality example.
        frames=self.root/"frames";frames.mkdir()
        for i in range(90):
            im=Image.new("RGB",(360,640),(30,45,64))
            d=ImageDraw.Draw(im)
            for x in range(0,360,20):
                d.line((x,0,x,640),fill=(55,75,90),width=2)
            for y in range(0,640,25):
                d.line((0,y,360,y),fill=(55,75,90),width=2)
            x=85+int(42*__import__('math').sin(i*.19))
            y=220+int(55*__import__('math').cos(i*.13))
            d.rectangle((x,y,x+105,y+95),fill=(235,204,80))
            im.save(frames/f"{i:03}.png")
        self.source=self.root/"source.mp4"
        run(["ffmpeg","-y","-v","error","-framerate","30","-i",str(frames/"%03d.png"),"-c:v","libx264","-threads","1","-pix_fmt","yuv420p",str(self.source)])
        self.ref=stage(self.source)
        self.direction={"version":1,"title":"Motion test","format":"vertical","style":"Consistency test","scenes":[
          {"scene_id":"s","narration":"The subject moves.","subject":"Test subject","action":"moving","setting":"test environment","intent":"process","visual_beat":"Show movement","motion_intent":"Localized movement","seconds":2.4,"motion_required":True}]}

    def test_contract_and_fail_closed(self):
        self.assertEqual(requests(self.direction)["asset_requests"][0]["preferred_asset"],"provided_video")
        with self.assertRaisesRegex(ValueError,"native video"):
            compile(self.direction,[{"scene_id":"s","visual_asset":{}}])
        plan=compile(self.direction,[{"scene_id":"s","video_asset":self.ref}])
        self.assertEqual(plan,validate(plan))
        self.assertEqual(plan["scenes"][0]["media_strategy"],"provided_video")
        for bad in ({**self.ref,"file":"../test.mp4"},{**self.ref,"start_seconds":True},{**self.ref,"origin":"unknown"}):
            with self.assertRaises(ValueError):validate_asset(bad)
        with patch.dict(os.environ,{"CREATOR_CLOUD":"1"}):
            with self.assertRaises(ValueError):validate(plan)
        with self.assertRaisesRegex(ValueError,"no looping"):
            load(self.ref,self.root/"long.mp4",(360,640),4,run)
        path=self.root/"assets"/self.ref["file"]
        path.write_bytes(self.source.read_bytes()+b"tampered")
        with self.assertRaisesRegex(ValueError,"SHA-256"):
            load(self.ref,self.root/"bad.mp4",(360,640),2.4,run)

    def test_decoded_source_and_final_preview(self):
        def speech(text,path,*a,**kw):
            run(["ffmpeg","-v","error","-y","-f","lavfi","-i","sine=frequency=500:duration=2.4","-ar","24000",str(path)])
            return []
        evidence=load(self.ref,self.root/"trim.mp4",(360,640),2.4,run)
        self.assertFalse(evidence["looped"])
        self.assertFalse(evidence["source_audio_used"])
        self.assertFalse(evidence["subject_motion_verified"])
        plan=compile(self.direction,[{"scene_id":"s","video_asset":self.ref}])
        plan["tts"]="espeak"
        with patch("creator_studio.engine.speak",side_effect=speech):
            result=produce_plan(plan,self.root/"production",360)
        self.assertEqual(result["status"],"preview_ready")
        clip=result["preview"]["clips"][0]
        self.assertEqual(clip["visual_source"]["kind"],"provided_motion_video")
        self.assertTrue(clip["media_request_fulfilled"])
        self.assertFalse(result["editorially_verified"])

    def test_static_video_rejected(self):
        still=self.root/"static.mp4"
        run(["ffmpeg","-y","-v","error","-loop","1","-i",str(self.root/"frames/000.png"),"-t","3","-r","30","-c:v","libx264","-threads","1","-pix_fmt","yuv420p",str(still)])
        ref=stage(still)
        with self.assertRaisesRegex(ValueError,"motion proxy"):
            load(ref,self.root/"out.mp4",(360,640),2.4,run)
