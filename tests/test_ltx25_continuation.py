import copy
import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from creator_studio import ltx25_continuation as c, ltx25_story as ltx


class ContinuationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        env=patch.dict(os.environ,{"CREATOR_CLOUD":"0"})
        env.start();self.addCleanup(env.stop)
        scene={"scene_id":"one","narration":"The cart moves.","subject":"Cart","action":"rolls",
               "setting":"road","intent":"process","visual_beat":"medium view","motion_intent":"rolls forward",
               "seconds":2,"motion_required":True}
        self.old={"version":1,"title":"Cart story","format":"landscape","style":"same red cart","scenes":[scene]}
        self.new=copy.deepcopy(self.old)
        self.new["scenes"].append(dict(scene,scene_id="two",action="slows"))
        self.image=self.root/"anchor.png"
        Image.new("RGB",ltx.SIZE,"red").save(self.image)
        self.bundle=self.root/"original"
        self.original=ltx.package(self.old,"one",self.bundle,keyframe=self.image,exact_prompt="Original exact prompt.")
        self.video=self.root/"reviewed.mp4"
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=red:s=1280x768:r=24:d=2",
                        "-f","lavfi","-i","color=green:s=1280x768:r=24:d=0.041667",
                        "-filter_complex","[0:v][1:v]concat=n=2:v=1:a=0[v]","-map","[v]",
                        "-frames:v","49","-c:v","libx264","-threads","1",str(self.video)],check=True,timeout=30)
        self.sha=hashlib.sha256(self.video.read_bytes()).hexdigest()

    def test_reuse_exact_first_graph_and_tail(self):
        dest=self.root/"extended"
        receipt=c.extend_initial(self.old,self.bundle,self.new,self.video,self.sha,dest)
        first=ltx.load_bundle(dest/"shot-1")
        second=ltx.load_bundle(dest/"shot-2")
        self.assertEqual(first["anchor_sha256"],self.original["anchor_sha256"])
        self.assertEqual(first["prompt"],self.original["prompt"])
        self.assertEqual(first["seed"],self.original["seed"])
        self.assertNotEqual(first["job_sha256"],self.original["job_sha256"])
        self.assertEqual(json.loads((dest/"shot-1/graph.json").read_text()),json.loads((self.bundle/"graph.json").read_text()))
        self.assertEqual(ltx.load_bundle(self.bundle),self.original)
        self.assertEqual(second["predecessor"]["job_sha256"],first["job_sha256"])
        self.assertEqual(second["predecessor"]["video_sha256"],self.sha)
        self.assertEqual((dest/"shot-2"/(second["anchor_sha256"]+".png")).read_bytes(),ltx._last_frame(self.video,self.sha))
        self.assertFalse(receipt["first_render_required"])
        self.assertFalse(receipt["approved"])
        self.assertEqual(receipt["remaining_render_count"],1)
        with self.assertRaises(FileExistsError):
            c.extend_initial(self.old,self.bundle,self.new,self.video,self.sha,dest)

    def test_reject_changes_and_wrong_reviewed_video(self):
        for key,value in (("style","different style"),("title","different title")):
            changed=copy.deepcopy(self.new);changed[key]=value
            with self.assertRaises(ValueError):
                c.extend_initial(self.old,self.bundle,changed,self.video,self.sha,self.root/"bad")
        changed=copy.deepcopy(self.new);changed["scenes"][0]["action"]="stops"
        with self.assertRaises(ValueError):
            c.extend_initial(self.old,self.bundle,changed,self.video,self.sha,self.root/"bad")
        with self.assertRaises(ValueError):
            c.extend_initial(self.old,self.bundle,self.new,self.video,"0"*64,self.root/"bad")
        self.assertFalse((self.root/"bad").exists())

    def test_reject_multi_scene_rebind_and_cleanup(self):
        with self.assertRaises(ValueError):
            c.extend_initial(self.new,self.bundle,self.new,self.video,self.sha,self.root/"bad")
        with self.assertRaises(ValueError):
            c.extend_initial(self.old,self.bundle,self.new,self.video,self.sha,self.root/"bad",next_seed=-1)
        self.assertFalse((self.root/"bad").exists())
