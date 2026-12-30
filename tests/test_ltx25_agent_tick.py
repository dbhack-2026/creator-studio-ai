import time
import unittest
from unittest.mock import patch

from creator_studio import ltx25_agent_tick as agent
import test_ltx25_autopilot as fixtures
from test_ltx25_review import response


class ObservationTests(unittest.TestCase):
    def observation(self, **changes):
        now = time.time()
        return {"owner":"owner","source":"kaggle_authenticated_gpu_quota_panel",
                "gpu_quota_text":"20h 33m available of 30h",
                "observed_at":now,"sessions_observed_at":now,"session_state":"unknown",**changes}

    def test_live_display_format(self):
        quota = agent.normalize_observation(self.observation(),"owner")
        self.assertEqual(quota["free_seconds"],20*3600+32*60)
        self.assertEqual(quota["session_state"],"unknown")

    def test_stale_mismatch_and_unknown_format(self):
        for key in ("observed_at","sessions_observed_at"):
            self.assertIsNone(agent.normalize_observation(self.observation(**{key:time.time()-301}),"owner"))
        for changes in ({"owner":"other"},{"gpu_quota_text":"$10 available"},
                        {"gpu_quota_text":"31h available of 30h"},{"gpu_quota_text":"20h 99m available of 30h"}):
            with self.assertRaises(ValueError):
                agent.normalize_observation(self.observation(**changes),"owner")


class APIBridgeTests(unittest.TestCase):
    def test_api_quota_cannot_infer_idle(self):
        now = time.time()
        snapshot = {"owner":"owner","source":"kaggle_official_cli_quota",
                    "free_seconds":3600,"observed_at":now,"session_state":"unknown"}
        policy = {"provider":{"owner":"owner"}}
        with patch.object(agent.autopilot,"tick",return_value={"action":"RECONCILE_PROVIDER_SESSION"}) as tick:
            result = agent.tick(object(),"project",policy=policy,api_snapshot=snapshot)
            self.assertEqual(result["action"],"RECONCILE_PROVIDER_SESSION")
            self.assertEqual(tick.call_args.kwargs["quota"]["session_state"],"unknown")
        with self.assertRaises(ValueError):
            agent.tick(object(),"project",policy=policy,api_snapshot=snapshot,observation={})


class AgentTests(unittest.TestCase):
    setUp=fixtures.AutopilotTests.setUp
    policy=fixtures.AutopilotTests.policy

    def test_observer_reviewer_and_replay_hold(self):
        p=self.policy()
        obs=ObservationTests().observation(owner=p["provider"]["owner"])
        def tick(**kwargs):
            return agent.tick(self.adapter,self.pid,policy=p,**kwargs)
        self.assertEqual(tick(observation=obs)["action"],"RECONCILE_PROVIDER_SESSION")
        obs["session_state"]="stopped"
        queued=tick(observation=obs)
        self.fake.aid=queued["attempt_id"]
        self.fake.state="succeeded"
        calls=[]
        def reviewer(req):
            calls.append(req)
            r=response(req["report"])
            r["checks"]["action_completion"]="uncertain"
            return r
        self.assertEqual(tick(reviewer=reviewer)["action"],"HOLD_FOR_EDITORIAL_REVIEW")
        self.assertEqual(tick(reviewer=reviewer)["action"],"HOLD_FOR_EDITORIAL_REVIEW")
        self.assertEqual(len(calls),1)
        self.assertEqual(self.fake.pushes,1)
        self.assertTrue(calls[0]["video_path"].endswith(calls[0]["report"]["source_sha256"]+".mp4"))

    def test_accepted_response_advances_only_next_tick(self):
        p=self.policy()
        obs=ObservationTests().observation(owner=p["provider"]["owner"],session_state="stopped")
        queued=agent.tick(self.adapter,self.pid,policy=p,observation=obs)
        self.fake.aid=queued["attempt_id"];self.fake.state="succeeded"
        result=agent.tick(self.adapter,self.pid,policy=p,reviewer=lambda req:response(req["report"]))
        self.assertEqual(result["action"],"SHOT_ACCEPTED")
        self.assertEqual(self.fake.pushes,1)
        obs.update(observed_at=time.time(),sessions_observed_at=time.time())
        result=agent.tick(self.adapter,self.pid,policy=p,observation=obs)
        self.assertEqual(result["action"],"MONITOR")
        self.assertEqual(self.fake.pushes,2)

    def test_interrupted_review_not_retried(self):
        p=self.policy()
        obs=ObservationTests().observation(owner=p["provider"]["owner"],session_state="stopped")
        queued=agent.tick(self.adapter,self.pid,policy=p,observation=obs)
        self.fake.aid=queued["attempt_id"];self.fake.state="succeeded"
        calls=[]
        def reviewer(req):
            calls.append(req)
            raise TimeoutError("fixture")
        for _ in range(2):
            result=agent.tick(self.adapter,self.pid,policy=p,reviewer=reviewer)
            self.assertEqual(result["action"],"HOLD_REVIEW_CALL_UNRESOLVED")
        self.assertEqual(len(calls),1)
