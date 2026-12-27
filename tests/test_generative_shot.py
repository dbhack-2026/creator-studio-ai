import copy
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from creator_studio import generative_shot as g


def direction():
    return {"version":1,"title":"Test","format":"landscape","style":"cinematic neutral daylight",
            "scenes":[{"scene_id":"one","narration":"A cart rolls along the path.",
                       "subject":"Cart","action":"rolls","setting":"path","intent":"process",
                       "visual_beat":"wide framing","motion_intent":"rolls forward","seconds":2,
                       "motion_required":True}]}


class GenerativeShotTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        env=patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_VIDEO_ROOT":str(self.root/"assets")})
        env.start();self.addCleanup(env.stop)
        self.img=self.root/"input.png"
        Image.new("RGB",(1280,720),(100,110,120)).save(self.img)

    def test_content_addressed_job_and_argv(self):
        bundle=self.root/"job"
        job=g.package(direction(),"one",self.img,bundle,seed=77)
        self.assertEqual(g.load_job(bundle),job)
        self.assertEqual(job["frames"],49)
        cmd=g.command(bundle,job,self.root,Path("/usr/bin/python3"),self.root/"out")
        self.assertIn("--conditioning_media_paths",cmd)
        self.assertIn("--prompt="+job["prompt"],cmd)
        self.assertIn("49",cmd)
        self.assertIn("1280",cmd)
        d=copy.deepcopy(job);d["seed"]=99
        (bundle/"job.json").write_text(json.dumps(d))
        with self.assertRaisesRegex(ValueError,"digest mismatch"):
            g.load_job(bundle)
        (bundle/"job.json").write_text(json.dumps(job))
        (bundle/"keyframe.png").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"digest mismatch"):
            g.load_job(bundle)

    def test_bounds_and_offline_gpu_failure(self):
        d=direction();d["scenes"][0]["motion_required"]=False
        with self.assertRaisesRegex(ValueError,"motion-required"):
            g.package(d,"one",self.img,self.root/"no")
        d=direction();d["scenes"][0]["seconds"]=10
        with self.assertRaisesRegex(ValueError,"2–8"):
            g.package(d,"one",self.img,self.root/"no")
        with patch.dict(os.environ,{"CREATOR_CLOUD":"1"}):
            with self.assertRaisesRegex(ValueError,"local"):
                g.package(direction(),"one",self.img,self.root/"no")
        bundle=self.root/"job";g.package(direction(),"one",self.img,bundle)
        with patch.object(g,"_gpu",side_effect=RuntimeError("GPU unavailable")):
            with self.assertRaisesRegex(RuntimeError,"GPU unavailable"):
                g.generate(bundle,self.root)
        self.assertFalse((bundle/"result.json").exists())

    def test_real_low_resolution_result_rejected(self):
        bundle=self.root/"job";g.package(direction(),"one",self.img,bundle)
        video=self.root/"bad.mp4"
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=gray:size=640x360:rate=24",
                        "-t","2","-c:v","libx264","-threads","1",str(video)],check=True,timeout=30)
        with self.assertRaisesRegex(ValueError,"native cinematic resolution"):
            g.import_external(bundle,video,self.root/"receipt.json")
        self.assertFalse((self.root/"receipt.json").exists())

    def test_native_periodic_grid_rejected_before_motion_or_staging(self):
        bundle=self.root/"job";g.package(direction(),"one",self.img,bundle)
        image=Image.new("RGB",(1280,720))
        image.putdata([(190,80,170) if (x//2+y//2)%2 else (65,145,80)
                       for y in range(720) for x in range(1280)])
        png=self.root/"grid.png";image.save(png)
        video=self.root/"grid.mp4"
        subprocess.run(["ffmpeg","-v","error","-loop","1","-i",str(png),
                        "-t","2","-r","24","-c:v","libx264","-pix_fmt","yuv420p",
                        "-threads","1",str(video)],check=True,timeout=30)
        with self.assertRaisesRegex(ValueError,"periodic grid corruption"):
            g.import_external(bundle,video,self.root/"receipt.json")
        self.assertFalse((self.root/"receipt.json").exists())
        self.assertFalse(any((self.root/"assets").glob("*.mp4")))

    def test_binding_requires_current_grid_evidence(self):
        bundle=self.root/"job";job=g.package(direction(),"one",self.img,bundle)
        receipt=self.root/"receipt.json"
        receipt.write_text(json.dumps({"job_sha256":job["job_sha256"],"scene_id":"one",
                                       "status":"awaiting_visual_review"}))
        with self.assertRaisesRegex(ValueError,"Re-import generated footage"):
            g.binding_for(direction(),bundle,receipt)
        for method in ("native_phase_coherence_proxy_v1","native_phase_coherence_proxy_v2"):
            old=json.loads(receipt.read_text());old["grid_artifact"]={"method":method,"status":"not_flagged"}
            receipt.write_text(json.dumps(old))
            with self.assertRaisesRegex(ValueError,"Re-import generated footage"):
                g.binding_for(direction(),bundle,receipt)

    def test_binding_disallows_stale_direction(self):
        bundle=self.root/"job";job=g.package(direction(),"one",self.img,bundle)
        receipt=self.root/"receipt.json"
        receipt.write_text(json.dumps({"job_sha256":job["job_sha256"],"scene_id":"one",
                                       "status":"awaiting_visual_review"}))
        d=direction();d["style"]="new shot style"
        with self.assertRaisesRegex(ValueError,"current scene"):
            g.binding_for(d,bundle,receipt)


