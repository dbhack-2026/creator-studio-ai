import contextlib
import io
import os
import subprocess
import unittest
from unittest.mock import patch

from creator_studio import kaggle_readiness_probe as probe

OWNED = "ref,title\nowner/example,Private example\n"
QUOTA = "resource,used,remaining,total,refreshAt\nGPU,1.25h,28.75h,30.00h,2026-12-31T00:00:00+00:00\n"

class ReadinessTests(unittest.TestCase):
    def run_probe(self, data, token="fake-token"):
        out = io.StringIO()
        with patch.dict(os.environ, {"KAGGLE_API_TOKEN": token}), patch.object(
            probe, "call", side_effect=data
        ) as call, contextlib.redirect_stdout(out):
            code = probe.main()
        return code, out.getvalue(), call.call_args_list

    def test_no_secret_stops_before_api(self):
        code, out, calls = self.run_probe([], "")
        self.assertEqual((code, calls), (1, []))
        self.assertIn("HOLD_SECRET_NOT_CONFIGURED", out)

    def test_success_never_dispatches_or_prints_raw_data(self):
        code, out, calls = self.run_probe([OWNED, QUOTA, OWNED])
        self.assertEqual(code, 0)
        self.assertEqual([c.args[0] for c in calls], ["DATASETS", "QUOTA", "NOTEBOOKS"])
        self.assertIn("GPU_DISPATCH_DISABLED", out)
        self.assertNotIn("owner/example", out)
        self.assertNotIn("28.75", out)
        self.assertNotIn("fake-token", out)

    def test_zero_quota_not_dispatch_permission(self):
        code, out, _ = self.run_probe([OWNED, QUOTA.replace("1.25h,28.75h", "30h,0h"), OWNED])
        self.assertEqual(code, 0)
        self.assertIn("KAGGLE_GPU_QUOTA_ZERO", out)
        self.assertIn("GPU_DISPATCH_DISABLED", out)

    def test_missing_gpu_fails_closed(self):
        code, out, calls = self.run_probe([OWNED, QUOTA.replace("GPU", "TPU")])
        self.assertEqual(code, 1)
        self.assertIn("HOLD_GPU_QUOTA_NOT_VERIFIED", out)
        self.assertEqual(len(calls), 2)

    def test_invalid_quota_fails_closed(self):
        for invalid in ["NaN", "-1", "999", "1h"]:
            with self.subTest(invalid=invalid), self.assertRaises(probe.Hold):
                probe.gpu_quota(QUOTA.replace("28.75h", invalid))

    def test_unknown_dataset_response_fails_closed(self):
        code, out, _ = self.run_probe(["raw private response fake-token"])
        self.assertEqual(code, 1)
        self.assertNotIn("fake-token", out)

    def test_cli_failure_does_not_leak(self):
        with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess(
            [], 1, "secret data", "secret token"
        )):
            with self.assertRaisesRegex(probe.Hold, "^HOLD_DATASETS_API_FAILED$"):
                probe.call("DATASETS")

    def test_only_read_only_cli_commands(self):
        self.assertEqual({tuple(args[:2]) for args in probe.COMMANDS.values()}, {
            ("datasets", "list"), ("quota", "--format"), ("kernels", "list")})

if __name__ == "__main__":
    unittest.main()
