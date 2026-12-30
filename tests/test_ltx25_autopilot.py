"""One-shot scheduler checks against real ledger and fake provider transport."""
import json
import time
import unittest

import test_kaggle_ltx25_adapter as fixtures
from test_ltx25_review import response
from creator_studio import ltx25_autopilot as auto, ltx25_flow as flow


class AutopilotTests(unittest.TestCase):
    setUp = fixtures.AdapterTests.setUp

    def policy(self):
        return {"project_id": self.pid, "expires_at": time.time()+3600,
                "max_project_seconds": 3600, "free_reserve_seconds": 100,
                "provider": {k:v for k,v in fixtures.CONFIG.items()
                             if k not in ("authorized", "opening_approved")},
                "openings": {self.fake.job["scene_id"]: {
                    "path":"first.png", "sha256":auto.digest(self.root/"first.png")}},
                "narrations":None}

    def quota(self, **kwargs):
        return {"free_seconds":2000,"observed_at":time.time(),"session_state":"stopped",**kwargs}

    def tick(self, policy, **kwargs):
        return auto.tick(self.adapter,self.pid,policy=policy,**kwargs)

    def test_fail_closed(self):
        p=self.policy()
        self.assertEqual(self.tick(p)["action"],"OBSERVE_PROVIDER_QUOTA")
        self.assertEqual(self.tick(p,quota=self.quota(observed_at=time.time()-301))["action"],"OBSERVE_PROVIDER_QUOTA")
        self.assertEqual(self.tick(p,quota=self.quota(session_state="running"))["action"],"RECONCILE_PROVIDER_SESSION")
        self.assertEqual(self.tick(p,quota=self.quota(free_seconds=1250))["action"],"HOLD_FREE_QUOTA_RESERVE")
        p["max_project_seconds"]=100
        self.assertEqual(self.tick(p,quota=self.quota())["action"],"HOLD_PROJECT_GPU_BUDGET")
        p["expires_at"]=time.time()-1
        self.assertEqual(self.tick(p,quota=self.quota())["action"],"HOLD_EXPIRED_PROJECT_AUTHORIZATION")
        self.assertEqual(self.fake.pushes,0)

    def test_keyframe_tampering(self):
        p=self.policy()
        (self.root/"first.png").write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError,"keyframe changed"):
            self.tick(p,quota=self.quota())
        self.assertEqual(self.fake.pushes,0)

    def test_end_to_end_continuation_and_budget(self):
        p=self.policy()
        p["max_project_seconds"]=1800
        result=self.tick(p,quota=self.quota())
        self.assertEqual(result["action"],"MONITOR")
        self.fake.aid=result["attempt_id"]
        self.adapter=flow.kaggle.Adapter(flow.jobs.Ledger(self.root),self.fake)
        self.assertEqual(self.tick(p,quota=self.quota())["action"],"MONITOR_EXISTING_JOB")
        self.fake.state="succeeded"
        result=self.tick(p)
        self.assertEqual(result["action"],"AWAIT_REVIEW")
        report=json.loads((self.root/result["quality_evidence"]).read_text())
        r=response(report)
        r["checks"]["action_completion"]="uncertain"
        file=self.root/"review.json"
        file.write_text(json.dumps(r))
        self.assertEqual(self.tick(p,review_response=file.name)["action"],"HOLD_FOR_EDITORIAL_REVIEW")
        r["checks"]["action_completion"]="pass"
        file.write_text(json.dumps(r))
        self.assertEqual(self.tick(p,review_response=file.name)["action"],"SHOT_ACCEPTED")
        self.assertEqual(self.tick(p,quota=self.quota())["action"],"HOLD_PROJECT_GPU_BUDGET")
        self.assertEqual((self.fake.pushes,self.fake.downloads),(1,1))
        # New owner-provisioned budget permits the exact approved-tail continuation.
        p["max_project_seconds"]=3600
        result=self.tick(p,quota=self.quota())
        self.assertEqual(result["action"],"MONITOR")
        attempts=self.ledger.status(self.pid)["attempts"]
        job=flow.story.load_bundle(self.root/attempts[-1]["bundle"])
        self.assertEqual(job["predecessor"]["video_sha256"],attempts[0]["source_sha"])
        self.assertEqual(self.fake.pushes,2)

    def test_atomic_budget_gate(self):
        result=self.adapter.submit(self.pid,"bundle",quota=self.quota(),
                                   max_project_seconds=1500,**fixtures.CONFIG)
        self.assertEqual(result["action"],"HOLD_PROJECT_GPU_BUDGET")
        self.assertEqual(self.fake.pushes,0)

    def test_expiry_after_preflight_blocks_reservation(self):
        result=self.adapter.submit(self.pid,"bundle",quota=self.quota(),
                                   authorization_expires_at=time.time()-1,**fixtures.CONFIG)
        self.assertEqual(result["action"],"HOLD_EXPIRED_PROJECT_AUTHORIZATION")
        self.assertEqual(self.fake.pushes,0)
        self.assertEqual(self.ledger.status(self.pid)["attempts"],[])

    def test_lost_ack_does_not_resubmit_even_after_expiry(self):
        p=self.policy()
        self.fake.lost=True
        self.assertEqual(self.tick(p,quota=self.quota())["action"],"RECONCILE_SUBMISSION")
        p["expires_at"]=time.time()-1
        self.fake.state="running"
        self.assertEqual(self.tick(p)["action"],"MONITOR_EXISTING_JOB")
        self.assertEqual(self.fake.pushes,1)
