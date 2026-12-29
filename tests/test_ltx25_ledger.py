"""CPU-only fault and concurrency tests; never call a provider."""
import concurrent.futures
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from creator_studio import ltx25_ledger as jobs, ltx25_production as production, ltx25_intake as intake
from test_ltx25_production import story
from test_ltx25_intake import frame, encode


def quota(seconds=2000, age=0):
    return {"free_seconds":seconds,"observed_at":time.time()-age,"session_state":"stopped"}


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        env = patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_VIDEO_ROOT":str(self.root/"assets")})
        env.start()
        self.addCleanup(env.stop)
        self.ledger = jobs.Ledger(self.root)
        self.story = story()
        self.pid = self.ledger.create(self.story)["project_id"]
        self.direction = production.plan_story(self.story,free_seconds=0)["chapters"][0]["direction"]
        self.image = self.root/"first.png"
        frame(0).save(self.image)
        production.resume(self.direction,[],self.root/"bundle",keyframe=self.image)

    def reserve(self, ledger=None, bundle="bundle", **kwargs):
        return (ledger or self.ledger).reserve(self.pid,bundle,quota=kwargs.pop("quota",quota()),
                                               opening_keyframe_approved=kwargs.pop("approved",True),**kwargs)

    def test_real_process_exit_and_concurrent_reserve(self):
        code = ("import os,sys,time; from creator_studio.ltx25_ledger import Ledger;"
                "l=Ledger(sys.argv[1]);r=l.reserve(sys.argv[2],'bundle',"
                "quota={'free_seconds':2000,'observed_at':time.time(),'session_state':'stopped'},"
                "opening_keyframe_approved=True);os._exit(0 if r['new_intent'] else 1)")
        subprocess.run([sys.executable,"-c",code,str(self.root),self.pid],check=True)
        reopened = jobs.Ledger(self.root)
        status = reopened.status(self.pid)
        self.assertEqual(status["decision"]["action"],"RECONCILE_EXISTING_ATTEMPT")
        self.assertIsNone(status["decision"]["provider_job_id"])
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: self.reserve(jobs.Ledger(self.root)),range(4)))
        self.assertFalse(any(x["new_intent"] for x in results))
        self.assertEqual(len({x["attempt"]["id"] for x in results}),1)
        self.assertEqual(len(reopened.status(self.pid)["events"]),1)
        self.assertEqual(reopened.path.stat().st_mode & 0o777,0o600)

    def test_parallel_first_reservation_and_other_project(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: self.reserve(jobs.Ledger(self.root)),range(4)))
        self.assertEqual(sum(x["new_intent"] for x in results),1)
        self.assertEqual(len({x["attempt"]["id"] for x in results}),1)
        another = story(); another["title"]="Another delivery"
        second = self.ledger.create(another)["project_id"]
        self.assertEqual(self.ledger.status(second)["decision"]["action"],"HOLD_OTHER_PROJECT")
        self.assertFalse(self.ledger.reserve(second,"bundle",quota=quota(),opening_keyframe_approved=True)["new_intent"])

    def test_review_restart_and_exact_continuation(self):
        a = self.reserve()["attempt"]["id"]
        for state in ("queued","running"):
            self.ledger.observe(a,state=state,provider_id="fake-job-1",evidence="CPU fixture")
        with self.assertRaises(ValueError):
            self.ledger.observe(a,state="succeeded",provider_id="different",evidence="wrong identity")
        with self.assertRaises(ValueError):
            self.ledger.resolve(a,evidence="not terminal",provider_stopped=True)
        self.ledger.observe(a,state="succeeded",provider_id="fake-job-1",evidence="fixture completed")
        source,receipt = self.root/"shot.mp4",self.root/"receipt.json"
        encode(source,0)
        intake.import_result(self.direction,self.root/"bundle",source,receipt)
        with self.assertRaises(ValueError):
            self.ledger.review(a,"../receipt.json",visual_pass=True,action_pass=True,evidence="invalid")
        self.ledger.review(a,"receipt.json",visual_pass=True,action_pass=True,evidence="synthetic review fixture")
        reopened = jobs.Ledger(self.root)
        r = reopened.status(self.pid,quota=quota())
        self.assertEqual(r["reviewed_shots"],1)
        self.assertEqual(r["decision"]["scene_id"],"s1")
        self.assertEqual([e["state"] for e in r["events"]],["intent","queued","running","succeeded","accepted"])
        self.assertFalse(r["published"])
        with self.assertRaises(ValueError):
            reopened.assembly_inputs(self.pid)
        review = production.attest(self.direction,self.root/"bundle",receipt,visual_pass=True,
                                   action_pass=True,evidence="synthetic review fixture")
        production.resume(self.direction,[(self.root/"bundle",receipt,review)],self.root/"next")
        with self.assertRaises(ValueError):
            self.reserve(reopened,"bundle")
        second = self.reserve(reopened,"next")
        self.assertTrue(second["new_intent"])
        self.assertEqual(second["attempt"]["scene"],"s1")
        self.assertEqual(reopened.status(self.pid)["reviewed_shots"],1)

    def test_quota_and_explicit_reconciliation(self):
        for q in (quota(1),quota(age=500),dict(quota(),session_state="running")):
            self.assertFalse(self.reserve(quota=q)["new_intent"])
        self.assertFalse(self.reserve(approved=False)["new_intent"])
        with self.assertRaises(ValueError):
            self.reserve(bundle="../bundle")
        a = self.reserve()["attempt"]["id"]
        with self.assertRaises(ValueError):
            self.ledger.resolve(a,evidence="Unknown",provider_stopped=True)
        self.ledger.observe(a,state="unknown",provider_id=None,evidence="Request acknowledgement lost")
        self.ledger.observe(a,state="unknown",provider_id=None,evidence="Routine poll")
        self.assertEqual(len(self.ledger.status(self.pid)["events"]),2)
        self.ledger.resolve(a,evidence="Confirmed no submission in fixture",provider_stopped=True,
                            no_submission_confirmed=True)
        self.assertEqual(self.reserve()["action"],"HOLD_ALREADY_RECORDED_JOB")
        production.resume(self.direction,[],self.root/"retry",keyframe=self.image,seed=43)
        second = self.reserve(bundle="retry")["attempt"]["id"]
        self.ledger.observe(second,state="failed",provider_id="fake-failed",evidence="fixture failure")
        self.assertFalse(self.reserve()["new_intent"])
        self.ledger.resolve(second,evidence="Fixture provider stopped",provider_stopped=True)
        self.assertEqual(self.reserve()["action"],"HOLD_ATTEMPT_BUDGET")
        self.assertFalse(self.ledger.create(self.story)["created"])
        with patch.dict(os.environ,{"CREATOR_VIDEO_ROOT":str(self.root/"different")}):
            with self.assertRaises(ValueError):
                jobs.Ledger(self.root)
        with patch.dict(os.environ,{"CREATOR_CLOUD":"1"}):
            with self.assertRaises(ValueError):
                jobs.Ledger(self.root)


if __name__=="__main__":
    unittest.main()
