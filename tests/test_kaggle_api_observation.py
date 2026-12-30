import time
import unittest
from creator_studio import kaggle_api_observation as api
from creator_studio import kaggle_readiness_probe as probe

REF = "owner/creator-shot-" + "a"*32
QUOTA = "resource,used,remaining,total,refreshAt\nGPU,1.25h,28.75h,30.00h,2026-12-31T00:00:00+00:00\n"
SIZES = {"models/a": 100, "models/b": 200}
FILES = "name,size\ncache/models/a,100\ncache/models/b,200\n"

class FakeCLI:
    def __init__(self, state="succeeded"):
        self.state = state
        self.calls = []
    def call(self, *args):
        self.calls.append(("kernels", *args))
        return "ref,title\n"+REF+",Private worker\n"
    def _call(self, *args):
        self.calls.append(args)
        return {
            ("quota","--format","csv"): QUOTA,
            ("datasets","list","--mine","--csv","--page","1"): "ref,title\nowner/"+api.CACHE_SLUG+",Cache\n",
            ("datasets","files","owner/"+api.CACHE_SLUG,"--csv","--page-size","200"): FILES,
        }[args]
    def status(self, ref):
        self.calls.append(("status",ref))
        return self.state

class ObservationTests(unittest.TestCase):
    def test_quota_conservative_and_unknown(self):
        snapshot = api.quota_snapshot(FakeCLI(), "owner")
        self.assertEqual(snapshot["free_seconds"], 28*3600+45*60-72)
        self.assertEqual(api.combine(snapshot, owner="owner")["session_state"],"unknown")

    def test_wrong_owner(self):
        with self.assertRaises(probe.Hold):
            api.quota_snapshot(FakeCLI(), "other")

    def test_session_attestation(self):
        snapshot = api.quota_snapshot(FakeCLI(), "owner")
        sessions = {"owner":"owner","source":"kaggle_authenticated_all_sessions_panel",
                    "observed_at":time.time(),"session_state":"stopped"}
        self.assertEqual(api.combine(snapshot,sessions,owner="owner")["session_state"],"stopped")
        for change in ({"owner":"other"},{"observed_at":time.time()-301},{"source":"notebook_status"}):
            self.assertEqual(api.combine(snapshot,{**sessions,**change},owner="owner")["session_state"],"unknown")

    def test_stale_and_forged_snapshot(self):
        snapshot = api.quota_snapshot(FakeCLI(),"owner")
        self.assertIsNone(api.combine({**snapshot,"observed_at":time.time()-301},owner="owner"))
        self.assertIsNone(api.combine({**snapshot,"session_state":"stopped"},owner="owner"))

    def test_cache_exact_metadata(self):
        api.verify_cache(FILES,SIZES)
        for bad in (FILES.replace("200","201"), FILES.replace("cache/models/b","other/models/b"),
                    FILES+"cache/models/a,100\n"):
            with self.assertRaises(probe.Hold):
                api.verify_cache(bad,SIZES)

    def test_readiness_checks_known_version_never_all_sessions(self):
        for state, marker in (("running","HOLD_RECENT_BATCH_ACTIVE"),
                              ("unknown","HOLD_RECENT_BATCH_STATUS_INCOMPLETE"),
                              ("succeeded","KAGGLE_RECENT_BATCH_STATUSES_TERMINAL")):
            cli=FakeCLI(state); logs=[]
            api.preflight(cli,SIZES,required_seconds=1227,emit=logs.append)
            self.assertIn(marker,logs)
            self.assertIn("ACCOUNT_WIDE_SESSION_STATE_UNVERIFIED",logs)
            self.assertIn("GPU_DISPATCH_DISABLED",logs)
            self.assertIn(("status",REF+"/1"),cli.calls)
            self.assertNotIn("owner", " ".join(logs))
            self.assertFalse(any("push" in c or "output" in c for c in cli.calls))

if __name__ == "__main__":
    unittest.main()
