import copy
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from creator_studio import ltx25_production as p, ltx25_story as ltx, ltx25_intake as intake, ltx25_supervisor as supervisor
from test_ltx25_intake import frame, encode


def scene(sid):
    return {"scene_id":sid,"narration":"The cart moves onward.","subject":"Cart",
            "action":"rolls","setting":"station","intent":"process","visual_beat":"wide view",
            "motion_intent":"roll forward","seconds":2,"motion_required":True}


def story():
    return {"version":1,"title":"Delivery","style":"same cart and fixed daylight",
            "chapters":[{"title":f"Part {c}","cut_reason":"Different camera angle",
                         "beats":[{"scene":scene(f"s{i}"),"start_state":f"Cart at mark {i}",
                                   "end_state":f"Cart at mark {i+1}","completion_evidence":"Wheels cross next mark"}
                                  for i in range(c*5,c*5+5)]} for c in range(3)]}


class ProductionTests(unittest.TestCase):
    def test_plan_and_quota(self):
        r=p.plan_story(story(),free_seconds=1000)
        self.assertEqual(r["edit_seconds"],30)
        self.assertEqual(r["shot_count"],15)
        self.assertEqual(r["cold_allocation_seconds_total"],18405)
        self.assertFalse(r["fits_observed_quota"])
        self.assertFalse(r["render_authorized"])
        self.assertIn("Wheels cross",r["chapters"][0]["direction"]["scenes"][0]["motion_intent"])
        self.assertTrue(p.plan_story(story(),free_seconds=18405)["fits_observed_quota"])

    def test_invalid_story(self):
        changes=[("start_state","wrong"),("end_state","Cart at mark 1"),
                 ("completion_evidence","")]
        for key,value in changes:
            s=story()
            s["chapters"][0]["beats"][1][key]=value
            with self.assertRaises(ValueError):
                p.plan_story(s,free_seconds=20000)
        s=story();s["chapters"][0]["beats"][0]["scene"]["narration"]="one two three four five six"
        with self.assertRaises(ValueError):
            p.plan_story(s,free_seconds=20000)
        s=story();s["chapters"][1]["beats"][0]["scene"]["scene_id"]="s0"
        with self.assertRaises(ValueError):
            p.plan_story(s,free_seconds=20000)

    def test_resume_exact_tail_and_separate_action_gate(self):
        with tempfile.TemporaryDirectory() as t, patch.dict(os.environ,{
                "CREATOR_CLOUD":"0","CREATOR_VIDEO_ROOT":str(Path(t)/"assets")}):
            root=Path(t)
            d=p.plan_story(story(),free_seconds=20000)["chapters"][0]["direction"]
            image=root/"first.png";frame(0).save(image)
            a,b=root/"a",root/"b"
            source=root/"a.mp4";receipt=root/"a.json"
            p.resume(d,[],a,keyframe=image)
            encode(source,0)
            r=intake.import_result(d,a,source,receipt)
            bad=p.attest(d,a,receipt,visual_pass=True,action_pass=False,evidence="Cart did not reach mark")
            with self.assertRaisesRegex(ValueError,"action review"):
                p.resume(d,[(a,receipt,bad)],b)
            self.assertFalse(b.exists())
            good=p.attest(d,a,receipt,visual_pass=True,action_pass=True,evidence="Operator saw cart cross mark")
            wrong=copy.deepcopy(good);wrong["source_sha256"]="0"*64
            with self.assertRaisesRegex(ValueError,"review required"):
                p.resume(d,[(a,receipt,wrong)],b)
            decision=supervisor.decide(story(),[[(a,receipt,good)],[],[]],
                quota={"free_seconds":2000,"observed_at":100,"session_state":"stopped"},now=101)
            self.assertEqual(decision["action"],"PREPARE_NEXT_SHOT_ONLY")
            self.assertEqual(decision["scene_id"],"s1")
            self.assertEqual(decision["reviewed_shots"],1)
            self.assertFalse(decision["gpu_started"])
            result=p.resume(d,[(a,receipt,good)],b)
            self.assertEqual(result["reused_shots"],1)
            self.assertEqual(result["next_scene_id"],"s1")
            self.assertEqual(result["job"]["predecessor"]["video_sha256"],r["source_sha256"])
            self.assertEqual((b/(result["job"]["anchor_sha256"]+".png")).read_bytes(),
                             ltx._last_frame(source,r["source_sha256"]))
            self.assertFalse(result["rendered"])


if __name__=="__main__":
    unittest.main()
