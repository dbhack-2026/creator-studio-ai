import copy
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw
from creator_studio.articulated_motion import ArticulatedRig, joint_poses, validate_rig, angle_at
from creator_studio.layered_motion import render, validate
from creator_studio.visual_asset import stage
from creator_studio.clips import _input
from creator_studio.engine import run

class ArticulatedMotionTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        env=patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_VISUAL_ROOT":str(self.root/"assets")});env.start();self.addCleanup(env.stop)
        self.base=Image.new("RGB",(360,640),(20,30,40));self.source=self.base.copy()
        d=ImageDraw.Draw(self.source);d.rectangle((65,270,155,290),fill=(240,30,30));d.rectangle((145,270,165,350),fill=(30,230,30));d.rectangle((145,343,176,365),fill=(30,30,240))
        def put(im):
            buf=io.BytesIO();im.save(buf,format="PNG");return stage(buf.getvalue())
        self.base_ref=put(self.base);self.source_ref=put(self.source)
        self.path=self.root/"base.png";self.base.save(self.path)
        def part(pid,parent,box,pivot,end):
            l,t,r,b=box
            return {"id":pid,"parent":parent,"polygon":[[l/360,t/640],[r/360,t/640],[r/360,b/640],[l/360,b/640]],"pivot":[pivot[0]/360,pivot[1]/640],
                    "angles":[{"at":0,"degrees":0},{"at":1,"degrees":end}]}
        self.parts=[part("upper",None,(65,270,155,290),(75,280),90),
            part("lower","upper",(145,270,165,350),(155,280),-90),
            part("load","lower",(145,343,176,365),(155,350),0)]
        self.motion={"effect":"layered_scene","source":self.source_ref,"detail_source":None,"actors":[],"wide":{"focus":[.5,.5],"zoom":1,"end_zoom":1},"detail":{"focus":[.5,.5],"zoom":1},"cut_fraction":.5,"flow":None,"single_shot":True,"articulated_rig":self.parts}

    def test_joint_positions_and_payload_orientation(self):
        p=joint_poses(self.parts,(360,640),1)
        self.assertAlmostEqual(p["upper"][0][0],75)
        self.assertAlmostEqual(p["lower"][0][0],75)
        self.assertAlmostEqual(p["lower"][0][1],360)
        self.assertAlmostEqual(p["load"][0][0],75)
        self.assertAlmostEqual(p["load"][0][1],430)
        self.assertAlmostEqual(p["load"][1],0)
        q=joint_poses(self.parts,(360,640),.5)
        self.assertAlmostEqual(q["lower"][1],0)
        self.assertAlmostEqual(q["lower"][0][0],75+80/2**.5)
        self.assertAlmostEqual(q["lower"][0][1],280+80/2**.5)

    def test_continuous_waypoint_velocity_and_acceleration(self):
        keys=[{"at":0,"degrees":0},{"at":.3,"degrees":15},{"at":.65,"degrees":27},{"at":1,"degrees":40}]
        e=1e-5
        for k in keys[1:-1]:
            t=k["at"];q=angle_at(keys,t)
            self.assertAlmostEqual(q,k["degrees"])
            left=(q-angle_at(keys,t-e))/e
            right=(angle_at(keys,t+e)-q)/e
            self.assertGreater(left,20)
            self.assertAlmostEqual(left,right,places=3)
            h=1e-4
            a0=(2*q-5*angle_at(keys,t-h)+4*angle_at(keys,t-2*h)-angle_at(keys,t-3*h))/h**2
            a1=(2*q-5*angle_at(keys,t+h)+4*angle_at(keys,t+2*h)-angle_at(keys,t+3*h))/h**2
            self.assertLess(abs(a0-a1),.1)
            self.assertLess(abs(a0),.1)
        values=[angle_at(keys,i/1000) for i in range(1001)]
        self.assertTrue(all(b>=a-1e-9 for a,b in zip(values,values[1:])))
        self.assertAlmostEqual(angle_at(keys,0),0)
        self.assertAlmostEqual(angle_at(keys,1),40)
        self.assertLess(abs(angle_at(keys,e)/e),.001)

    def test_holds_reversal_and_world_orientation(self):
        keys=[{"at":0,"degrees":0},{"at":.2,"degrees":0},{"at":.5,"degrees":20},{"at":.8,"degrees":-10},{"at":1,"degrees":-10}]
        self.assertEqual(angle_at(keys,.1),0)
        self.assertEqual(angle_at(keys,.9),-10)
        self.assertTrue(all(-10-1e-9<=angle_at(keys,i/1000)<=20+1e-9 for i in range(1001)))
        parts=copy.deepcopy(self.parts)
        parts[1]["angles"]=[{"at":0,"degrees":0},{"at":.7,"degrees":30},{"at":1,"degrees":30}]
        parts[2]["orientation"]="world_fixed"
        parts=validate_rig(parts)
        for t in (0,.1,.3,.5,.7,.9,1):
            poses=joint_poses(parts,(360,640),t)
            self.assertEqual(poses["load"][1],0)
            x,y=poses["load"][0];u,v=poses["lower"][0]
            self.assertAlmostEqual(((x-u)**2+(y-v)**2)**.5,70)
        parts[2]["angles"][-1]["degrees"]=5
        with self.assertRaisesRegex(ValueError,"World-fixed"):
            validate_rig(parts)

    def test_validation_and_fingerprint(self):
        self.assertEqual(validate(validate(self.motion)),validate(self.motion))
        for mutate in (
            lambda p:p[0].update(parent="load"),
            lambda p:p[1].update(parent="load"),
            lambda p:p[1].update(id="upper"),
            lambda p:p[0]["angles"][0].update(degrees=5),
            lambda p:p[0].update(pivot=[.9,.9]),
        ):
            bad=copy.deepcopy(self.parts);mutate(bad)
            with self.assertRaises(ValueError):validate_rig(bad)
        bad=copy.deepcopy(self.motion);bad.pop("single_shot")
        with self.assertRaises(ValueError):validate(bad)
        bad=copy.deepcopy(self.motion);bad["rig_timing"]="other"
        with self.assertRaises(ValueError):validate(bad)
        plan={"schema_version":1,"title":"Linked action","format":"vertical","tts":"espeak","stock":False,"scenes":[{"scene_id":"a","narration":"A linkage moves.","subject":"linkage","action":"moving","setting":"workshop","media_strategy":"provided_image","visual_asset":{**self.base_ref,"motion":self.motion}}]}
        changed=copy.deepcopy(plan);changed["scenes"][0]["visual_asset"]["motion"]["articulated_rig"][0]["angles"][1]["degrees"]=80
        self.assertNotEqual(_input(plan,"a",360)[1],_input(changed,"a",360)[1])
        legacy=copy.deepcopy(plan);legacy["scenes"][0]["visual_asset"]["motion"]["rig_timing"]="legacy"
        self.assertNotEqual(_input(plan,"a",360)[1],_input(legacy,"a",360)[1])

    def test_decoded_linkage_and_payload(self):
        out=self.root/"rig.mp4"
        info=render(self.path,out,(360,640),2.4,self.motion)
        self.assertEqual(info["articulated_part_count"],3)
        self.assertEqual(info["native_fps"],30)
        self.assertEqual(info["rendered_frames"],72)
        self.assertTrue(info["native_cadence_matches_export"])
        self.assertEqual(info["rig_timing"],"smooth_c2")
        self.assertEqual(info["articulated_joints"][2]["parent"],"lower")
        def frame(t):
            f=self.root/"frame.png"
            run(["ffmpeg","-v","error","-y","-ss",str(t),"-i",str(out),"-frames:v","1","-threads","1",str(f)])
            with Image.open(f) as im:return im.copy()
        first,last=frame(0),frame(2.3)
        self.assertGreater(first.getpixel((158,355))[2],180)
        self.assertGreater(last.getpixel((79,435))[2],180)
        self.assertLess(last.getpixel((158,355))[2],80)
        self.assertGreater(last.getpixel((75,320))[0],180)
        self.assertGreater(last.getpixel((75,400))[1],180)
        self.assertEqual(first.getpixel((300,100)),last.getpixel((300,100)))
        with self.assertRaisesRegex(ValueError,"aspect ratio"):
            ArticulatedRig(self.source,(640,360),self.parts)
        (self.root/"assets"/self.source_ref["file"]).write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError,"SHA-256"):
            render(self.path,self.root/"bad.mp4",(360,640),2.4,self.motion)
