import base64
import copy
import hashlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw
from creator_studio import orchestrator as o
from creator_studio.engine import run
from creator_studio.visual_asset import stage

class OrchestratorTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        env=patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_ORCHESTRATOR_ROOT":str(self.root/"projects"),
            "CREATOR_VISUAL_ROOT":str(self.root/"images"),"CREATOR_NARRATION_ROOT":str(self.root/"speech")})
        env.start();self.addCleanup(env.stop)
        (self.root/"speech").mkdir()
        self.direction={"version":1,"title":"River currents","format":"vertical","style":"Cinematic science","scenes":[]}
        self.bindings=[]
        for sid,subject,color in [("river","River current",(22,70,95)),("stream","Stream flow",(45,95,65))]:
            narration=f"{subject} moves through the channel."
            self.direction["scenes"].append({"scene_id":sid,"narration":narration,"subject":subject,"action":"flows","setting":"channel","intent":"process","visual_beat":"Water travels","motion_intent":"Localized current","seconds":3})
            # Synthetic speech only for decoded workflow regression; not a quality claim.
            audio=self.root/"speech"/(sid+".wav")
            run(["ffmpeg","-v","error","-f","lavfi","-i",f"flite=text='{narration}':voice=slt",
                 "-ar","24000","-ac","1",str(audio)])
            self.bindings.append(self.binding(sid,color,{"file":audio.name,"sha256":hashlib.sha256(audio.read_bytes()).hexdigest()}))

    def binding(self,sid,color,narration):
        im=Image.new("RGB",(360,640),color);d=ImageDraw.Draw(im)
        for x in range(45,315,8):d.line((x,190,x+15,410),fill=(130,180,190),width=3)
        b=io.BytesIO();im.save(b,format="PNG");asset=stage(b.getvalue())
        report={"version":1,"scene_id":sid,"source_sha256":asset["sha256"],"origin":"operator_reviewed","regions":[
            {"id":"water","label":"test current","role":"moving_material","polygon":[[.15,.3],[.85,.3],[.85,.65],[.15,.65]],
             "effect":{"kind":"advected_water","direction":[1,0],"speed":1,"strength":.7}}]}
        return {"scene_id":sid,"visual_asset":asset,"semantic_map":report,"narration_asset":narration}

    def report(self,packet,failed=None):
        # Simulate director response to exercise transitions, not editorial validation.
        checks={k:"pass" for k in packet["checks"]}
        if failed:checks[failed]="fail"
        return {"project_id":packet["project_id"],"scene_id":packet["scene_id"],"origin":"operator_reviewed","video_sha256":packet["video_sha256"],"proxy_sha256":packet["proxy_sha256"],
                "checks":checks,"notes":"Synthetic fixture workflow test; not actual editorial approval."}

    def test_actual_render_review_revision_and_assembly(self):
        pid=o.start("River dynamics",resolution=360)["project_id"]
        self.assertEqual(o.status(pid)["stage"],"awaiting_direction")
        o.direct(pid,self.direction);o.bind(pid,self.bindings)
        with self.assertRaises(ValueError):o.assemble(pid)
        a=o.render_next(pid,"river")
        self.assertEqual(a["status"],"awaiting_review")
        packet=o.review_request(pid,"river")
        self.assertGreater(len(base64.b64decode(packet["review_mp4_base64"])),1000)
        bad=self.report(packet);bad["proxy_sha256"]="0"*64
        with self.assertRaises(ValueError):o.review(pid,bad,"river")
        bad=self.report(packet);bad["scene_id"]="stream"
        with self.assertRaises(ValueError):o.review(pid,bad,"river")
        o.review(pid,self.report(packet),"river")
        self.assertEqual(o.status(pid)["scenes"]["river"]["status"],"locked")
        with self.assertRaises(ValueError):o.render_next(pid,"river")
        b=o.render_next(pid,"stream")
        diagnostic=o.assemble_diagnostic(pid)
        self.assertEqual(diagnostic["review_status"],"diagnostic_not_approved")
        self.assertEqual(o.status(pid)["scenes"]["stream"]["status"],"awaiting_review")
        self.assertEqual(o.assemble_diagnostic(pid)["export_id"],diagnostic["export_id"])
        with self.assertRaises(ValueError):o.assemble(pid)
        packet=o.review_request(pid,"stream")
        o.review(pid,self.report(packet,"edges"),"stream")
        with self.assertRaises(ValueError):o.assemble(pid)
        with self.assertRaises(ValueError):o.revise(pid,"stream",self.bindings[1])
        new=self.binding("stream",(25,120,95),self.bindings[1]["narration_asset"])
        o.revise(pid,"stream",new)
        b2=o.render_next(pid,"stream")
        self.assertNotEqual(b["version"],b2["version"])
        self.assertEqual(o.status(pid)["scenes"]["river"]["version"],a["version"])
        packet=o.review_request(pid,"stream");o.review(pid,self.report(packet),"stream")
        result=o.assemble(pid)
        self.assertEqual(result["stage"],"awaiting_film_review")
        self.assertEqual(result["export"]["assembly"],"frame_locked_v1")
        self.assertTrue(result["export"]["audio_audit"]["passes"])
        self.assertEqual(result["export"]["technical_blockers"],[])
        self.assertTrue((self.root/"projects"/pid/result["export"]["relative_video"]).exists())
        packet=o.review_request(pid)
        self.assertGreater(packet["duration_seconds"],4)
        final=o.review(pid,self.report(packet))
        self.assertEqual(final["stage"],"ready_for_user_review")
        self.assertTrue(final["user_approval_required"])
        self.assertFalse(final["published"])

    def test_topic_intake_and_cloud_denied(self):
        p=o.start("Ancient architecture",resolution=360)["project_id"]
        with self.assertRaises(ValueError):o.status("../secret")
        with self.assertRaises(ValueError):o.bind(p,self.bindings)
        invalid=copy.deepcopy(self.direction);invalid["format"]="landscape"
        with self.assertRaises(ValueError):o.direct(p,invalid)
        with patch.dict(os.environ,{"CREATOR_CLOUD":"1"}):
            with self.assertRaises(ValueError):o.start("Blocked")
