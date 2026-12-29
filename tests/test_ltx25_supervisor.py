import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from creator_studio import ltx25_supervisor as s
from test_ltx25_production import story

class SupervisorTests(unittest.TestCase):
    def setUp(self):
        self.story=story()
        self.prefix=[[],[],[]]
        self.quota={"free_seconds":2000,"observed_at":100,"session_state":"stopped"}

    def test_topic_and_keyframe_then_only_one_shot(self):
        self.assertEqual(s.decide(None,[])["action"],"REQUEST_DIRECTOR_PLAN")
        self.assertEqual(s.decide(self.story,self.prefix)["action"],"REQUEST_CHAPTER_OPENING_KEYFRAME")
        self.assertEqual(s.decide(self.story,self.prefix,keyframe_ready=True)["action"],"OBSERVE_PROVIDER_QUOTA")
        a=s.decide(self.story,self.prefix,keyframe_ready=True,quota=self.quota,now=101)
        self.assertEqual(a["action"],"PREPARE_NEXT_SHOT_ONLY")
        self.assertEqual(a["chapter_index"],0)
        self.assertEqual(a["scene_id"],"s0")
        self.assertFalse(a["gpu_started"])
        self.assertFalse(a["published"])
        self.assertEqual(a,s.decide(self.story,self.prefix,keyframe_ready=True,quota=self.quota,now=101))

    def test_resource_and_active_job_gates(self):
        def decide(**kw):
            return s.decide(self.story,self.prefix,keyframe_ready=True,**kw)["action"]
        self.assertEqual(decide(now=401,quota=self.quota),"OBSERVE_PROVIDER_QUOTA")
        self.assertEqual(decide(now=101,quota={**self.quota,"free_seconds":300}),"HOLD_INSUFFICIENT_FREE_QUOTA")
        self.assertEqual(decide(now=101,quota={**self.quota,"session_state":"unknown"}),"RECONCILE_PROVIDER_SESSION")
        for state,action in (("running","MONITOR_EXISTING_JOB"),("succeeded","RETRIEVE_AND_REVIEW_SHOT"),
                             ("failed","HOLD_FOR_DIAGNOSIS"),("unknown","RECONCILE_EXISTING_JOB")):
            self.assertEqual(decide(now=101,quota=self.quota,task={"scene_id":"s0","state":state,"provider_job_id":"123"}),action)
        with self.assertRaises(ValueError):
            decide(task={"scene_id":"s5","state":"running","provider_job_id":"123"})

    def test_unrelated_story_inputs_use_same_controller(self):
        for title,subject,setting in (("Rocket repair","Astronaut","Orbital station"),
                                      ("Desert rescue","Hiker","Desert canyon"),
                                      ("Lost manuscript","Archivist","Museum")):
            candidate=story()
            candidate["title"]=title
            for chapter in candidate["chapters"]:
                for beat in chapter["beats"]:
                    beat["scene"]["subject"]=subject
                    beat["scene"]["setting"]=setting
            result=s.decide(candidate,self.prefix,keyframe_ready=True,quota=self.quota,now=101)
            self.assertEqual(result["story_title"],title)
            self.assertEqual(result["action"],"PREPARE_NEXT_SHOT_ONLY")
            self.assertEqual(result["chapter_index"],0)

    def test_reject_parallel_chapters(self):
        with self.assertRaisesRegex(ValueError,"Later chapter"):
            s.decide(self.story,[[],[("future",)],[]])

    def test_release_is_bound_to_reviewed_bytes_and_never_publishes(self):
        # Gate unit fixture only: final decoder/editorial checks are external.
        import hashlib
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"film.mp4";p.write_bytes(b"test-version")
            digest=hashlib.sha256(p.read_bytes()).hexdigest()
            review={"sha256":digest,"visual_pass":True,"audio_pass":True,"continuity_pass":True,
                    "rights_pass":True,"disclosure_required":True}
            self.assertEqual(s.release_decision(p,final_review=review)["action"],"AWAIT_EXPLICIT_PUBLICATION_APPROVAL")
            result=s.release_decision(p,final_review=review,approved_sha256=digest)
            self.assertEqual(result["action"],"PREPARE_PUBLICATION_METADATA_FOR_APPROVAL")
            self.assertFalse(result["published"])
            p.write_bytes(b"changed")
            self.assertEqual(s.release_decision(p,final_review=review,approved_sha256=digest)["action"],"HOLD_FULL_FILM_REVIEW")

if __name__=="__main__": unittest.main()
