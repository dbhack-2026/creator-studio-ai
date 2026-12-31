import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from creator_studio.free_render_router import Router, ProviderSnapshot


class RouterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.r = Router(Path(self.tmp.name)/"state.db")
        self.job = dict(job_sha256="a"*64, profile="ltx", predecessor=None,anchor_sha256="b"*64)
        self.fast = ProviderSnapshot("fast", 1000, True, True, True, ("ltx",),
                                     600, 20, 100, 5, "observed quota", 140)
        self.slow = replace(self.fast,name="slow",queue_seconds=100)

    def tearDown(self):
        self.r.close()
        self.tmp.cleanup()

    def test_fastest_eligible_provider(self):
        a = self.r._reserve_verified(self.job,[self.slow,self.fast],now=1001)
        self.assertEqual(a["provider"],"fast")

    def test_policy_quota_cost_and_freshness_gate(self):
        for s in [replace(self.fast,production_permitted=False),
                  replace(self.fast,zero_out_of_pocket_verified=False),
                  replace(self.fast,remaining_seconds=139),
                  replace(self.fast,compatible_profiles=("other",)),
                  replace(self.fast,observed_at=600),
                  replace(self.fast,required_quota_seconds=20)]:
            with self.assertRaises(ValueError):
                self.r._reserve_verified(self.job,[s],now=1001)

    def test_unknown_blocks_duplicates_across_providers(self):
        a = self.r._reserve_verified(self.job,[self.fast],now=1001)
        self.r.mark_unknown(a["attempt_id"])
        with self.assertRaises(ValueError):
            self.r._reserve_verified(self.job,[self.slow],now=1002)
        self.r.close_unrendered(a["attempt_id"],"verified terminal cancelled, no output")
        b = self.r._reserve_verified(self.job,[self.slow],now=1002)
        self.assertEqual(b["provider"],"slow")

    def test_provider_lock_and_quota_refresh(self):
        a = self.r._reserve_verified(self.job,[self.fast],now=1001)
        other = dict(self.job,job_sha256="c"*64)
        with self.assertRaises(ValueError):
            self.r._reserve_verified(other,[self.fast],now=1002)
        self.r.close_unrendered(a["attempt_id"],"no submission verified")
        with self.assertRaises(ValueError):
            self.r._reserve_verified(other,[self.fast],now=1002)

    def test_continuation_waits_for_correct_predecessor(self):
        j = dict(self.job,job_sha256="c"*64,predecessor={"job_sha256":"a"*64,"video_sha256":"d"*64})
        with self.assertRaises(ValueError):
            self.r._reserve_verified(j,[self.fast],now=1001)
        self.r.db.execute("INSERT INTO attempts VALUES(?,?,?,?,?,?,?,?,?)",
            ("old","a"*64,"other","accepted","review",999,"remote","d"*64,"wrong"))
        with self.assertRaises(ValueError):
            self.r._reserve_verified(j,[self.fast],now=1001)
        self.r.db.execute("UPDATE attempts SET tail_sha=?",("b"*64,))
        self.assertEqual(self.r._reserve_verified(j,[self.fast],now=1001)["provider"],"fast")

    def test_result_receipt_matches_exact_provider_attempt(self):
        a = self.r._reserve_verified(self.job,[self.fast],now=1001)
        self.r.mark_submitted(a["attempt_id"],"remote-1")
        with self.assertRaises(ValueError):
            self.r.mark_review(a["attempt_id"],"remote-2","d"*64,"verified")
        self.r.mark_review(a["attempt_id"],"remote-1","d"*64,"verified provider receipt")
        with self.assertRaises(ValueError):
            self.r._reserve_verified(self.job,[self.slow],now=1002)

    def test_persistence_after_reopen(self):
        self.r._reserve_verified(self.job,[self.fast],now=1001)
        self.r.close()
        self.r = Router(Path(self.tmp.name)/"state.db")
        with self.assertRaises(ValueError):
            self.r._reserve_verified(self.job,[self.slow],now=1002)


if __name__ == "__main__":
    unittest.main()
