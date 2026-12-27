import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from creator_studio import generative_shot as g, video_asset, shot_transition as t
from creator_studio.grid_artifact import METHOD


class ShotTransitionTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        env=patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_VIDEO_ROOT":str(self.root/"assets")})
        env.start(); self.addCleanup(env.stop)
        self.direction={"version":1,"title":"Two connected shots","format":"landscape",
                        "style":"continuous daylight","scenes":[
             {"scene_id":sid,"narration":"A cart moves along the path.",
              "subject":"Cart","action":"rolls","setting":"path","intent":"process",
              "visual_beat":"medium shot","motion_intent":"rolls forward",
              "seconds":2,"motion_required":True} for sid in ("one","two")]}
        self.bundle=[];self.receipt=[]
        for i,color in enumerate(("red","blue")):
            key=self.root/f"{i}.png"
            Image.new("RGB",(1280,720),color).save(key)
            bundle=self.root/f"job{i}"
            job=g.package(self.direction,self.direction["scenes"][i]["scene_id"],key,bundle)
            video=self.root/f"source{i}.mp4"
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i",f"color={color}:size=1280x720:rate=24",
                            "-t","2","-c:v","libx264","-threads","1",str(video)],check=True,timeout=30)
            ref=video_asset.stage(video,origin="ai_generated")
            receipt=self.root/f"receipt{i}.json"
            # Fixture verifies bytes and evidence transport, not motion admission.
            receipt.write_text(json.dumps({"job_sha256":job["job_sha256"],"scene_id":job["scene_id"],
                "status":"awaiting_visual_review","source_sha256":ref["sha256"],"video_asset":ref,
                "grid_artifact":{"method":METHOD,"status":"not_flagged"}}))
            self.bundle.append(bundle);self.receipt.append(receipt)

    def review(self,dest="review"):
        return t.review(self.direction,self.bundle[0],self.receipt[0],self.bundle[1],self.receipt[1],self.root/dest)

    def test_real_decoded_boundary_sheet_and_hash(self):
        result=self.review()
        sheet=self.root/"review"/"transition.png"
        self.assertEqual(result["contact_sheet_sha256"],hashlib.sha256(sheet.read_bytes()).hexdigest())
        self.assertGreater(result["boundary_rgb_mean_absolute_difference"],100)
        self.assertLess(result["outgoing_anchor_rgb_difference"],5)
        self.assertEqual(result["outgoing"]["scene_id"],"one")
        self.assertEqual(result["incoming"]["scene_id"],"two")
        self.assertFalse(result["approved"])
        self.assertFalse(result["identity_verified"])
        self.assertEqual(json.loads((sheet.parent/"transition.json").read_text()),result)
        with Image.open(sheet) as im:
            self.assertEqual(im.size,(804,1028))
            self.assertGreater(im.getpixel((20,50))[0],240)
            self.assertGreater(im.getpixel((420,50))[2],240)

    def test_reverse_or_repeated_scene_rejected(self):
        with self.assertRaisesRegex(ValueError,"consecutive"):
            t.review(self.direction,self.bundle[1],self.receipt[1],self.bundle[0],self.receipt[0],self.root/"bad")
        self.assertFalse((self.root/"bad").exists())

    def test_changed_source_is_rejected_without_partial_evidence(self):
        ref=json.loads(self.receipt[1].read_text())["video_asset"]
        (video_asset._root()/ref["file"]).write_bytes(b"bad")
        with self.assertRaises(ValueError):
            self.review()
        self.assertFalse((self.root/"review").exists())

    def test_same_source_is_rejected(self):
        first=json.loads(self.receipt[0].read_text())
        second=json.loads(self.receipt[1].read_text())
        second.update(video_asset=first["video_asset"],source_sha256=first["source_sha256"])
        self.receipt[1].write_text(json.dumps(second))
        with self.assertRaisesRegex(ValueError,"distinct"):
            self.review()
        self.assertFalse((self.root/"review").exists())
