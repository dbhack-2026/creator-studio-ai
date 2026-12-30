import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from creator_studio import kaggle_controller_probe as probe
from creator_studio import ltx25_ledger as ledger, ltx25_agent_tick as agent
from creator_studio.kaggle_ltx25_adapter import ProviderError

REF = "owner/creator-shot-" + "a"*32
REF2 = "owner/creator-shot-" + "b"*32
CONTROLLER = "owner/" + probe.CONTROLLER_SLUG

class FakeCLI:
    def __init__(self, states, output="name,size\ncreator-pilot-ledger/jobs.sqlite3,1048576\n"):
        self.states, self.output, self.calls = states, output, []
    def status(self, ref):
        self.calls.append(("status", ref))
        v = self.states[ref]
        if isinstance(v, Exception):
            raise v
        return v
    def call(self, *args):
        self.calls.append(args)
        if args[0] == "files":
            return self.output
        return "ref,title\n"+REF+",Worker\n"+REF2+",Another\n"

class ControllerTests(unittest.TestCase):
    def test_missing_version_does_not_hide_active(self):
        cli = FakeCLI({REF+"/1":ProviderError("NOT_FOUND"), REF2+"/1":"running", CONTROLLER:"succeeded"})
        logs = []
        probe.inspect(cli, emit=logs.append)
        for marker in ("HOLD_BATCH_STATUS_NOT_FOUND","HOLD_RECENT_BATCH_ACTIVE",
                       "HOLD_RECENT_BATCH_STATUS_INCOMPLETE","KAGGLE_CONTROLLER_SAVED_LEDGER_METADATA_VISIBLE",
                       "HOLD_CONTROLLER_EXACT_VERSION_AND_PRIVATE_STATE_REQUIRED","GPU_DISPATCH_DISABLED"):
            self.assertIn(marker, logs)
        self.assertNotIn("owner/", " ".join(logs))
        self.assertFalse(any(c[0] in ("output","push","delete") for c in cli.calls))

    def test_controller_absent(self):
        cli = FakeCLI({CONTROLLER:ProviderError("NOT_FOUND")})
        logs=[]
        probe.controller_inventory(cli,"owner",emit=logs.append)
        self.assertIn("HOLD_CONTROLLER_STATUS_NOT_FOUND",logs)
        self.assertEqual(cli.calls,[("status",CONTROLLER)])

    def test_invalid_inventory(self):
        for output in ("name,size\ncreator-pilot-ledger/jobs.sqlite3,999999999\n",
                       "name,size\nother.sqlite3,4096\n"):
            logs=[]
            probe.controller_inventory(FakeCLI({CONTROLLER:"succeeded"},output),"owner",emit=logs.append)
            self.assertIn("HOLD_CONTROLLER_SAVED_LEDGER_NOT_VERIFIED",logs)

    def test_reconciliation_does_not_require_quota(self):
        state = Mock()
        state.status.return_value = {"decision":{"action":"MONITOR_EXISTING_JOB"}}
        policy = {"provider":{"owner":"owner"}}
        with patch("sys.argv", ["agent","private","project","--policy","policy.json","--api-quota"]), \
             patch.object(agent.jobs,"Ledger",return_value=state) as opened, \
             patch.object(agent.jobs,"_read_json",return_value=policy), \
             patch.object(agent.kaggle,"Adapter"), \
             patch.object(agent.api_observation,"quota_snapshot") as snapshot, \
             patch.object(agent,"tick",return_value={"action":"MONITOR"}) as tick, \
             contextlib.redirect_stdout(io.StringIO()):
            agent.main()
        opened.assert_called_once_with("private",existing_only=True)
        snapshot.assert_not_called()
        self.assertIsNone(tick.call_args.kwargs["api_snapshot"])

    def test_existing_only_prevents_new_state(self):
        with tempfile.TemporaryDirectory() as root, patch.dict("os.environ", {"CREATOR_CLOUD":"0","CREATOR_VIDEO_ROOT":root+"/assets"}):
            missing = Path(root)/"missing"
            with self.assertRaises(FileNotFoundError):
                ledger.Ledger(missing,existing_only=True)
            self.assertFalse(missing.exists())
            with self.assertRaises(FileNotFoundError):
                ledger.Ledger(root,existing_only=True)
            self.assertFalse((Path(root)/"jobs.sqlite3").exists())
            original = ledger.Ledger(root)
            reopened = ledger.Ledger(root,existing_only=True)
            self.assertEqual(original.path,reopened.path)
            original.path.unlink()
            with self.assertRaises(Exception):
                with reopened._transaction():
                    pass
            self.assertFalse(original.path.exists())

if __name__ == "__main__":
    unittest.main()
