import time
import unittest
from unittest.mock import patch

import test_kaggle_ltx25_adapter as fixtures
from creator_studio import ltx25_flow as flow


def quota():
    return {"observed_at": time.time(), "session_state": "stopped", "free_seconds": 2000}


class FlowTests(unittest.TestCase):
    setUp = fixtures.AdapterTests.setUp
    submit = fixtures.AdapterTests.submit

    def step(self, **kwargs):
        return flow.advance(self.adapter, self.pid, **kwargs)

    def test_prepare_replay_and_quota(self):
        self.assertEqual(self.step()["action"], "REQUEST_CHAPTER_OPENING_KEYFRAME")
        self.assertEqual(self.step(opening="first.png")["action"], "OBSERVE_PROVIDER_QUOTA")
        result = self.step(opening="first.png", quota=quota())
        self.assertEqual(self.step(opening="first.png", quota=quota())["bundle"], result["bundle"])
        self.assertEqual(self.fake.pushes, 0)
        (self.root/result["bundle"]/"job.json").write_text("{}")
        with self.assertRaises(ValueError):
            self.step(opening="first.png", quota=quota())

    def test_failure_never_retries(self):
        self.submit()
        self.fake.state = "failed"
        self.assertEqual(self.step()["action"], "MONITOR_EXISTING_JOB")
        self.assertEqual(self.step(read_provider=True)["action"], "HOLD_FOR_DIAGNOSIS")
        self.assertEqual(self.step(read_provider=True)["action"], "HOLD_FOR_DIAGNOSIS")
        self.assertEqual((self.fake.pushes, self.fake.downloads), (1, 0))

    def test_retrieve_restart_review_and_continue(self):
        aid = self.fake.aid = self.submit()["attempt_id"]
        self.fake.state = "succeeded"
        result = self.step(read_provider=True)
        self.assertEqual(result["action"], "AWAIT_REVIEW")
        self.adapter = flow.kaggle.Adapter(flow.jobs.Ledger(self.root), self.fake)
        self.assertEqual(self.step(read_provider=True), result)
        self.assertEqual(self.ledger.status(self.pid)["reviewed_shots"], 0)
        row = self.ledger.review(aid, result["receipt"], visual_pass=True,
                                 action_pass=True, evidence="Synthetic review fixture")
        prepared = self.step(quota=quota())
        self.assertEqual(prepared["action"], "AWAIT_SUBMISSION_AUTHORIZATION")
        job = flow.story.load_bundle(self.root/prepared["bundle"])
        self.assertEqual(job["predecessor"]["video_sha256"], row["source_sha"])
        self.assertEqual((self.fake.pushes, self.fake.downloads), (1, 1))

    def test_export_only_after_ledger_gate(self):
        (self.root/"voices.json").write_text("{}")
        with patch.object(flow.assembly, "assemble_story") as encode:
            self.step(narrations="voices.json")
            encode.assert_not_called()
            ready = {"decision": {"action": "ASSEMBLE_AND_REVIEW_PRIVATE_FILM"}}
            with patch.object(self.ledger, "status", return_value=ready):
                with self.assertRaisesRegex(ValueError, "Complete and reconcile"):
                    self.step(narrations="voices.json")
                encode.assert_not_called()
                inputs = {"story": self.story, "reviewed_prefixes": [[]]}
                with patch.object(self.ledger, "assembly_inputs", return_value=inputs):
                    result = self.step(narrations="voices.json")
                    self.assertFalse(result["published"])
                    (self.root/result["video"]).touch()
                    self.assertEqual(self.step(narrations="voices.json")["action"], "HOLD_EXISTING_EXPORT")
                    encode.assert_called_once()

    def test_exact_authorization_and_no_duplicate_submission(self):
        config = {k: v for k, v in fixtures.CONFIG.items() if k not in ("authorized", "opening_approved")}
        (self.root/"config.json").write_text(flow.json.dumps(config))
        options = dict(opening="first.png", quota=quota())
        job = self.step(**options)["job_sha"]
        with self.assertRaisesRegex(ValueError, "Authorization differs"):
            self.step(**options, authorize_job="0"*64, provider="config.json")
        self.assertEqual(self.fake.pushes, 0)
        options.update(authorize_job=job, provider="config.json")
        self.assertEqual(self.step(**options)["action"], "MONITOR")
        self.assertEqual(self.step(**options)["action"], "MONITOR_EXISTING_JOB")
        self.assertEqual(self.fake.pushes, 1)
