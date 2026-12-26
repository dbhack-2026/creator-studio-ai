import hashlib
import math
import os
import tempfile
import unittest
import wave
from array import array
from pathlib import Path
from unittest.mock import patch
from creator_studio.sound_cues import mix,validate_cues
from creator_studio.clips import _input
from creator_studio.visual_asset import stage
from creator_studio.engine import render
from PIL import Image
import io

class SoundCueTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        env=patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_SOUND_ROOT":str(self.root),"CREATOR_VISUAL_ROOT":str(self.root/"images"),"CREATOR_NARRATION_ROOT":str(self.root)})
        env.start();self.addCleanup(env.stop)
        def wav(path,seconds,amp,freq):
            with wave.open(str(path),"wb") as f:
                f.setparams((1,2,24000,0,"NONE","not compressed"))
                f.writeframes(array("h",(round(amp*math.sin(i*freq*2*math.pi/24000)) for i in range(round(seconds*24000)))).tobytes())
        self.voice=self.root/"voice.wav";wav(self.voice,2,5500,180)
        self.fx=self.root/"fx.wav";wav(self.fx,1,8500,720)
        self.asset={"file":"fx.wav","sha256":hashlib.sha256(self.fx.read_bytes()).hexdigest(),"origin":"operator_original"}
        self.cue={"asset":self.asset,"start":{"kind":"fraction","at":.25},"end":{"kind":"fraction","at":.9},"peak_db":-16}
    def test_sample_exact_mix_no_loop(self):
        out=self.root/"mixed.wav"
        r=mix(self.voice,out,[self.cue],2)
        self.assertEqual(r["scene_samples"],96000)
        self.assertEqual(r["cues"][0]["start_samples"],24000)
        self.assertEqual(r["cues"][0]["end_samples"],72000)
        self.assertFalse(r["cues"][0]["looped"])
        with wave.open(str(out)) as f:
            self.assertEqual(f.getnframes(),96000)
        self.assertNotEqual(self.voice.read_bytes(),out.read_bytes())
    def test_state_and_joint_anchors(self):
        state={"asset":self.asset,"start":{"kind":"state_track","index":0,"edge":"start"},"end":{"kind":"fraction","at":1},"peak_db":-20}
        motion={"state_tracks":[{"start":.2,"end":.5}]}
        r=mix(self.voice,self.root/"state.wav",[state],2,motion=motion,receipt={"state_tracks":[{"start_seconds":.39,"end_seconds":.98}]})
        self.assertEqual(r["cues"][0]["start_samples"],18720)
        with self.assertRaises(ValueError):mix(self.voice,self.root/"missing.wav",[state],2,motion=motion)
        joint={"asset":self.asset,"start":{"kind":"joint_key","part":"arm","key":1},"end":{"kind":"joint_key","part":"arm","key":2},"peak_db":-20}
        motion={"articulated_rig":[{"id":"arm","angles":[{"at":0},{"at":.2},{"at":.6},{"at":1}]}]}
        receipt={"articulated_joints":motion["articulated_rig"],"rendered_frames":60,"native_fps":30}
        r=mix(self.voice,self.root/"joint.wav",[joint],2,motion=motion,receipt=receipt)
        self.assertEqual(r["cues"][0]["start_samples"],18880)
        self.assertEqual(r["cues"][0]["requested_end_samples"],56640)
    def test_fail_closed(self):
        for cue in ({**self.cue,"asset":{**self.asset,"file":"../fx.wav"}},{**self.cue,"start":{"kind":"joint_key","part":"missing","key":0}},{**self.cue,"end":{"kind":"fraction","at":.1}}):
            with self.assertRaises(ValueError):validate_cues([cue])
        self.fx.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"SHA-256"):mix(self.voice,self.root/"bad.wav",[self.cue],2)
        self.assertFalse((self.root/"bad.wav").exists())
        with patch.dict(os.environ,{"CREATOR_CLOUD":"1"}):
            with self.assertRaises(ValueError):validate_cues([self.cue])
    def test_integrated_scene_render_and_identity(self):
        im=Image.new("RGB",(360,640),(65,100,140));b=io.BytesIO();im.save(b,format="PNG");visual=stage(b.getvalue())
        plan={"schema_version":1,"title":"Sound proof","format":"vertical","tts":"espeak","stock":False,
              "scenes":[{"scene_id":"sound","narration":"A sound plays.","subject":"machine","action":"moving","setting":"workshop","media_strategy":"provided_image","visual_asset":visual,
                "narration_asset":{"file":"voice.wav","sha256":hashlib.sha256(self.voice.read_bytes()).hexdigest()},"sound_cues":[self.cue]}]}
        other={**plan,"scenes":[{**plan["scenes"][0],"sound_cues":[{**self.cue,"peak_db":-20}]}]}
        self.assertNotEqual(_input(plan,"sound",360)[1],_input(other,"sound",360)[1])
        r=render(plan,self.root/"output",360)
        evidence=r["visual_sources"][0]["sound_cue_evidence"]
        self.assertEqual(evidence["cue_count"],1)
        self.assertEqual(evidence["scene_samples"],96000)
        self.assertTrue(evidence["narration_clock_preserved"])
