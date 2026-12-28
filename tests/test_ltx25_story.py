import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from creator_studio import ltx25_story as ltx


class LTX25StoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        env = patch.dict(os.environ, {"CREATOR_CLOUD": "0"})
        env.start(); self.addCleanup(env.stop)
        self.direction = {"version":1,"title":"Connected story","format":"landscape","style":"same red cart and daylight",
            "scenes":[{"scene_id":sid,"narration":"The cart moves forward.","subject":"Cart","action":"rolls",
                       "setting":"road","intent":"process","visual_beat":"medium view","motion_intent":"rolls forward",
                       "seconds":2,"motion_required":True} for sid in ("one","two","three")]}
        self.image = self.root/"initial.png"
        Image.new("RGB",ltx.SIZE,"red").save(self.image)
        self.first= self.root/"one"
        self.job=ltx.package(self.direction,"one",self.first,keyframe=self.image)
        self.video=self.root/"clip.mp4"
        # 48 red frames followed by one green frame: exact last-frame handoff test.
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=c=red:s=1280x768:r=24:d=2",
                        "-f","lavfi","-i","color=c=green:s=1280x768:r=24:d=0.041667",
                        "-filter_complex","[0:v][1:v]concat=n=2:v=1:a=0[v]","-map","[v]",
                        "-frames:v","49","-c:v","libx264","-threads","1",str(self.video)],check=True,timeout=30)
        self.sha=hashlib.sha256(self.video.read_bytes()).hexdigest()

    def test_graph_exact_profile(self):
        g=json.loads((self.first/"graph.json").read_text())
        self.assertEqual(len(g),33)
        self.assertEqual(g["356"]["inputs"],{"width":640,"height":384,"length":49,"batch_size":1})
        self.assertEqual(g["397"]["inputs"]["sigmas"],"1.0, 0.99375, 0.9875, 0.98125, 0.975, 0.909375, 0.725, 0.421875, 0.0")
        self.assertEqual(g["396"]["inputs"]["sigmas"],"0.85, 0.7250, 0.4219, 0.0")
        self.assertEqual(g["374"]["inputs"]["tile_size"],256)
        self.assertEqual(g["395"]["inputs"]["image"],self.job["anchor_sha256"]+".png")
        self.assertEqual(g["370"]["inputs"]["fps"],24)
        self.assertEqual(ltx.load_bundle(self.first),self.job)
        self.assertNotIn("approved",self.job)

    def test_controlled_parity_prompt_and_anchor(self):
        prompt="Same reference. Same camera. Exact test prompt."
        dest=self.root/"parity"
        job=ltx.package(self.direction,"one",dest,keyframe=self.image,exact_prompt=prompt,
                        expected_anchor_sha=self.job["anchor_sha256"])
        self.assertEqual(job["prompt"],prompt)
        self.assertEqual(json.loads((dest/"graph.json").read_text())["364"]["inputs"]["text"],prompt)
        self.assertEqual(ltx.load_bundle(dest),job)
        with self.assertRaisesRegex(ValueError,"anchor SHA mismatch"):
            ltx.package(self.direction,"one",self.root/"bad",keyframe=self.image,
                        exact_prompt=prompt,expected_anchor_sha="0"*64)
        self.assertFalse((self.root/"bad").exists())
        with self.assertRaisesRegex(ValueError,"initial shot"):
            ltx.package(self.direction,"two",self.root/"bad",predecessor=self.first,
                        reviewed_video=self.video,reviewed_sha256=self.sha,exact_prompt=prompt)

    def test_exact_last_decoded_frame(self):
        dst=self.root/"two"
        j=ltx.package(self.direction,"two",dst,predecessor=self.first,
                      reviewed_video=self.video,reviewed_sha256=self.sha,seed=43)
        self.assertEqual(j["predecessor"]["frame_index"],48)
        self.assertEqual(j["predecessor"]["video_sha256"],self.sha)
        with Image.open(dst/(j["anchor_sha256"]+".png")) as im:
            r,g,b=im.getpixel((400,300))
            self.assertGreater(g,r+70)
            self.assertEqual(im.size,ltx.SIZE)
        self.assertEqual(ltx.load_bundle(dst),j)

    def test_reject_wrong_order_and_changed_bytes(self):
        for sid, sha in (("three",self.sha),("two","0"*64)):
            with self.assertRaises(ValueError):
                ltx.package(self.direction,sid,self.root/"bad",predecessor=self.first,
                            reviewed_video=self.video,reviewed_sha256=sha)
            self.assertFalse((self.root/"bad").exists())

    def test_tampered_graph(self):
        g=json.loads((self.first/"graph.json").read_text())
        g["356"]["inputs"]["length"]=121
        (self.first/"graph.json").write_text(json.dumps(g))
        with self.assertRaisesRegex(ValueError,"Graph changed"):
            ltx.load_bundle(self.first)

    def test_reject_untested_duration_and_cloud(self):
        self.direction["scenes"][0]["seconds"]=5
        with self.assertRaises(ValueError):
            ltx.package(self.direction,"one",self.root/"bad",keyframe=self.image)
        with patch.dict(os.environ,{"CREATOR_CLOUD":"1"}), self.assertRaises(ValueError):
            ltx.package(self.direction,"one",self.root/"bad",keyframe=self.image)
