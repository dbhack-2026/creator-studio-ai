import hashlib
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

from creator_studio import kaggle_ltx25_restore as r, kaggle_ltx25 as worker, ltx25_story as ltx


class RuntimeRecoveryTest(unittest.TestCase):
    def test_observed_manifest_matches_render_profile(self):
        self.assertEqual(set(r.WEIGHT_SIZES), {
            worker.MODEL_FOLDERS[k] + "/" + v for k,v in ltx.WEIGHTS.items()})
        self.assertEqual(sum(r.WEIGHT_SIZES.values()), 39689918812)
        self.assertEqual(r.MODEL_REVISION, ltx.PROFILE["model_revision"])
        self.assertEqual(set(r.WEIGHT_SHA256), set(r.WEIGHT_SIZES))
        for digest in r.WEIGHT_SHA256.values():
            self.assertRegex(digest, r"^[0-9a-f]{64}$")
        self.assertEqual(r.BASE_VERSIONS["torch"], "2.11.0+cu130")

    def test_cold_budget_refuses_consuming_render_reserve(self):
        args = dict(session_started=1000, quota_observed_at=1000, now=1000,
                    remaining_seconds=1227, setup_seconds=720)
        self.assertTrue(r._budget(**args)["fits"])
        args["now"] = 1001
        with self.assertRaises(ValueError):
            r._budget(**args)
        args.update(now=1000, remaining_seconds=2000, setup_seconds=719)
        with self.assertRaises(ValueError):
            r._budget(**args)

    def test_bounded_child_timeout_and_no_launch_after_deadline(self):
        with patch.object(r, "KILL_RESERVE", 0.1):
            with self.assertRaises(TimeoutError):
                r._run([sys.executable, "-c", "pass"], time.monotonic()-1, label="expired")
            with self.assertRaises(r.subprocess.TimeoutExpired):
                r._run([sys.executable, "-c", "import time; time.sleep(60)"],
                       time.monotonic()+0.4, label="fixture")

    def test_verified_cache_reused_and_tampering_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            name="vae/fixture.safetensors"
            path=root/name;path.parent.mkdir()
            data=b"fixture"
            meta=types.SimpleNamespace(rfilename=name,size=len(data),
                    lfs=types.SimpleNamespace(sha256=hashlib.sha256(data).hexdigest()))
            info=types.SimpleNamespace(sha=ltx.PROFILE["model_revision"],siblings=[meta])
            def fetch(**kwargs):
                self.assertEqual(kwargs["revision"],ltx.PROFILE["model_revision"])
                path.write_bytes(data);return str(path)
            download=Mock(side_effect=fetch)
            fake_hub=types.SimpleNamespace(HfApi=lambda:types.SimpleNamespace(model_info=lambda *a,**k:info),
                                           hf_hub_download=download)
            fake_secret=types.SimpleNamespace(UserSecretsClient=lambda:types.SimpleNamespace(get_secret=lambda _: "fixture"))
            with patch.dict(sys.modules,{"huggingface_hub":fake_hub,"kaggle_secrets":fake_secret}), \
                    patch.object(r,"WEIGHT_SIZES",{name:len(data)}), \
                    patch.object(r,"WEIGHT_SHA256",{name:hashlib.sha256(data).hexdigest()}), \
                    patch.object(r,"DISK_RESERVE",0):
                r._download_weights(root)
                r._download_weights(root, cache_only=True)
                self.assertEqual(download.call_count,1)
                path.write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError,"Weight bytes"):
                    r._download_weights(root)
                self.assertEqual(download.call_count,1)
                path.unlink()
                with self.assertRaisesRegex(ValueError,"no fallback download"):
                    r._download_weights(root, cache_only=True)
                self.assertEqual(download.call_count,1)
                meta.size=99
                with self.assertRaisesRegex(ValueError,"metadata"):
                    r._download_weights(root)

    def test_cache_verifies_without_hub_or_secret_and_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            name="vae/fixture.safetensors"
            path=root/name;path.parent.mkdir()
            data=b"fixture"
            path.write_bytes(data)
            with patch.dict(sys.modules,{"huggingface_hub":None,"kaggle_secrets":None}), \
                    patch.object(r,"WEIGHT_SIZES",{name:len(data)}), \
                    patch.object(r,"WEIGHT_SHA256",{name:hashlib.sha256(data).hexdigest()}):
                r._download_weights(root,cache_only=True)
                path.write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError,"Weight bytes"):
                    r._download_weights(root,cache_only=True)
                path.unlink()
                with self.assertRaisesRegex(ValueError,"no fallback download"):
                    r._download_weights(root,cache_only=True)

    def test_mount_materializes_local_and_rejects_tampered_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve(); source=root/"mount"; target=root/"scratch"
            name="vae/fixture.safetensors"; data=b"fixture"
            src=source/name; src.parent.mkdir(parents=True);src.write_bytes(data)
            with patch.object(r,"WEIGHT_SIZES",{name:len(data)}), \
                    patch.object(r,"WEIGHT_SHA256",{name:hashlib.sha256(data).hexdigest()}), \
                    patch.object(r,"DISK_RESERVE",0):
                r._stage_mounted_weights(source,target)
                dst=target/name
                self.assertEqual(dst.read_bytes(),data)
                self.assertFalse(dst.is_symlink())
                r._stage_mounted_weights(source,target)
                dst.unlink();src.write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError,"Weight bytes"):
                    r._stage_mounted_weights(source,target)
                self.assertFalse(dst.exists())
                self.assertFalse(dst.with_name(dst.name+".partial").exists())
                src.write_bytes(data)
                dst.with_name(dst.name+".partial").write_bytes(b"incomplete")
                with self.assertRaisesRegex(ValueError,"Incomplete previous"):
                    r._stage_mounted_weights(source,target)

    def test_bad_cache_size_and_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); name="test.safetensors";path=root/name
            path.write_bytes(b"short")
            self.assertEqual(r._check_weights(root,{name:10}),[name])
            path.unlink();path.symlink_to(root/"missing")
            with self.assertRaises(ValueError):
                r._check_weights(root,{name:10})

    def test_insufficient_quota_does_not_touch_runtime(self):
        with patch.object(worker,"inspect_bundle") as inspect, patch.object(r,"_run") as run:
            with self.assertRaises(ValueError):
                r.restore("unused", code_sha="a"*40, session_started=time.time()-10,
                          quota_observed_at=time.time()-5, remaining_seconds=300, setup_seconds=720)
            inspect.assert_not_called();run.assert_not_called()


if __name__=="__main__":
    unittest.main()
