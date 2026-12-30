"""Fake provider transport, real ledger and native fixture verification."""
import json
import os
import subprocess
import sys
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from creator_studio import (kaggle_ltx25_adapter as adapter, kaggle_ltx25 as runtime,
                            ltx25_ledger as jobs, ltx25_production as production,
                            ltx25_story as ltx, generative_shot as g)
from test_ltx25_production import story
from test_ltx25_intake import frame, encode

SHA="a"*40
OWNER="example"
CONFIG=dict(owner=OWNER,code_sha=SHA,cache_dataset=OWNER+"/approved-cache",
            cache_mount="/kaggle/input/approved-cache",opening_approved=True,authorized=True)


class Fake:
    def __init__(self):
        self.pushes=0
        self.state="queued"
        self.lost=False
        self.downloads=0
        self.bad=False
        self.cache_ready=True

    def cache_preflight(self,dataset,mount):
        if not self.cache_ready:
            raise ValueError("Incomplete model cache inventory")

    def bundle_preflight(self,dataset,mount,files):
        self.bundle_inventory=(dataset,mount,files)
        if not self.cache_ready:
            raise ValueError("Missing private input")

    def push(self,path,seconds):
        self.pushes+=1
        self.meta=json.loads((path/"kernel-metadata.json").read_text())
        self.script=(path/"worker.py").read_text()
        compile(self.script,"worker.py","exec")
        self.seconds=seconds
        if self.lost:
            raise TimeoutError("fixture lost acknowledgement")

    def status(self,ref):
        return self.state

    def download(self,ref,path,job_sha):
        self.downloads+=1
        out=path/("creator-shot-"+job_sha)
        out.mkdir()
        encode(out/"clip.mp4",0)
        job=self.job
        evidence={"job_sha256":job_sha,"code_sha":SHA,
                  "graph_sha256":g._digest(g._canonical(ltx.graph(job["prompt"],job["seed"],job["anchor_sha256"]+".png"))),
                  "comfy_sha":ltx.PROFILE["comfy_revision"],
                  "model_revision_operator_attested":ltx.PROFILE["model_revision"],
                  "profile":ltx.PROFILE["id"],"source_file":"clip.mp4",
                  "runtime_flags":ltx.PROFILE["flags"]+runtime.BENCHMARK_EXTRA_FLAGS,
                  "runtime_env":runtime.BENCHMARK_ENV,"approved":False,
                  "source_sha256":g._digest((out/"clip.mp4").read_bytes()),
                  "status":"awaiting_independent_intake_and_visual_review"}
        (out/"render-receipt.json").write_text(json.dumps(evidence))
        (out/"attempt.json").write_text(json.dumps({"attempt_id":"wrong" if self.bad else self.aid,
                                                 "job_sha":job_sha,"code_sha":SHA}))


class AdapterTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        env=patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_VIDEO_ROOT":str(self.root/"assets")})
        env.start();self.addCleanup(env.stop)
        self.ledger=jobs.Ledger(self.root)
        self.story=story()
        self.pid=self.ledger.create(self.story)["project_id"]
        direction=production.plan_story(self.story,free_seconds=0)["chapters"][0]["direction"]
        image=self.root/"first.png";frame(0).save(image)
        production.resume(direction,[],self.root/"bundle",keyframe=image)
        self.fake=Fake()
        self.fake.job=ltx.load_bundle(self.root/"bundle")
        self.adapter=adapter.Adapter(self.ledger,self.fake)

    def submit(self,**kwargs):
        config={**CONFIG,**kwargs}
        q=config.pop("quota",{"free_seconds":2000,"observed_at":time.time(),"session_state":"stopped"})
        return self.adapter.submit(self.pid,"bundle",quota=q,**config)

    def test_authorization_quota_and_private_configuration(self):
        with self.assertRaises(ValueError):self.submit(authorized=False)
        with self.assertRaises(ValueError):self.submit(cache_dataset="other/cache")
        self.assertFalse(self.submit(quota={"free_seconds":2,"observed_at":time.time(),"session_state":"stopped"})["new_intent"])
        self.assertEqual(self.fake.pushes,0)
        result=self.submit()
        self.assertEqual(result["action"],"MONITOR")
        self.assertEqual(self.fake.meta["is_private"],"true")
        self.assertEqual(self.fake.meta["machine_shape"],"NvidiaTeslaT4")
        self.assertLessEqual(self.fake.seconds,1800)
        self.assertIn("--weight-cache",self.fake.script)
        self.assertIn("'setup_seconds': 720",self.fake.script)
        self.assertIn("'required_seconds': 1227",self.fake.script)
        self.assertIn("Checkout consumed cold setup/render reserve",self.fake.script)
        self.assertIn("kaggle_ltx25_restore",self.fake.script)
        self.assertIn("kaggle_ltx25",self.fake.script)
        self.assertFalse(self.submit()["new_intent"])
        self.assertEqual(self.fake.pushes,1)

    def test_lost_ack_restart_no_resubmit(self):
        self.fake.lost=True
        result=self.submit()
        aid=result["attempt_id"]
        self.assertEqual(result["action"],"RECONCILE_SUBMISSION")
        self.adapter=adapter.Adapter(jobs.Ledger(self.root),self.fake)
        self.assertFalse(self.submit()["new_intent"])
        self.fake.state="unknown"
        self.assertEqual(self.adapter.poll(aid,authorized=True)["state"],"unknown")
        self.fake.state="running"
        self.assertEqual(self.adapter.poll(aid,authorized=True)["state"],"running")
        self.fake.state="failed"
        self.assertEqual(self.adapter.poll(aid,authorized=True)["state"],"failed")
        self.assertFalse(self.submit()["new_intent"])
        self.assertEqual(self.fake.pushes,1)

    def test_v1_upgrade_preserves_pending_attempt_and_events(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with sqlite3.connect(root/self.ledger.path.name) as db:
                db.execute("""CREATE TABLE IF NOT EXISTS attempts(
       id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
       chapter INTEGER NOT NULL, scene TEXT NOT NULL, job_sha TEXT NOT NULL UNIQUE,
       bundle TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN
       ('intent','unknown','queued','running','succeeded','failed','rejected','accepted','closed')),
       provider_id TEXT UNIQUE, evidence TEXT NOT NULL, receipt TEXT, review TEXT,
       source_sha TEXT, quota TEXT NOT NULL, updated REAL NOT NULL)""")
                for sql in jobs.SCHEMA:
                    db.execute(sql)
                db.execute("INSERT INTO projects VALUES('p','{}',1)")
                db.execute("INSERT INTO attempts VALUES('a','p',0,'s','hash','bundle','queued','ref','ack',NULL,NULL,NULL,'{}',1)")
                db.execute("INSERT INTO events VALUES(1,'a','queued','ref','ack',1)")
                db.execute("PRAGMA user_version=1")
            db.close()
            (root/self.ledger.path.name).chmod(0o600)
            upgraded=jobs.Ledger(root)
            with upgraded._transaction() as db:
                self.assertEqual(tuple(db.execute("SELECT job_sha,retry FROM attempts").fetchone()),("hash",0))
                self.assertEqual(db.execute("SELECT evidence FROM events").fetchone()[0],"ack")
                self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())

    def test_explicit_cancelled_retry_is_single_use(self):
        first=self.submit()
        aid=first["attempt_id"]
        self.fake.state="unknown"
        self.adapter.poll(aid,authorized=True)
        self.fake.state="cancelled"
        self.adapter.poll(aid,authorized=True)
        self.assertFalse(self.submit(retry_cancelled=aid)["new_intent"])
        self.ledger.resolve(aid,evidence="Stopped",provider_stopped=True)
        self.assertFalse(self.submit()["new_intent"])
        second=self.submit(retry_cancelled=aid)
        self.assertNotEqual(first["provider_id"],second["provider_id"])
        self.adapter.poll(second["attempt_id"],authorized=True)
        self.ledger.resolve(second["attempt_id"],evidence="Stopped",provider_stopped=True)
        for previous in (aid,second["attempt_id"]):
            self.assertFalse(self.submit(retry_cancelled=previous)["new_intent"])
        self.assertEqual(self.fake.pushes,2)

    def test_running_cancellation_stays_blocked(self):
        aid=self.submit()["attempt_id"]
        for state in ("running","cancelled"):
            self.fake.state=state
            self.adapter.poll(aid,authorized=True)
        self.ledger.resolve(aid,evidence="Stopped",provider_stopped=True)
        self.assertFalse(self.submit(retry_cancelled=aid)["new_intent"])
        self.assertEqual(self.fake.pushes,1)

    def test_retrieve_validates_attempt_and_real_clip_never_approves(self):
        result=self.submit()
        aid=self.fake.aid=result["attempt_id"]
        with self.assertRaises(ValueError):self.adapter.retrieve(aid,authorized=True)
        self.fake.state="succeeded"
        self.adapter.poll(aid,authorized=True)
        self.fake.bad=True
        with self.assertRaisesRegex(ValueError,"reserved attempt"):
            self.adapter.retrieve(aid,authorized=True)
        self.fake.bad=False
        output=self.adapter.retrieve(aid,authorized=True)
        receipt=self.root/output["receipt"]
        self.assertFalse(json.loads(receipt.read_text())["approved"])
        self.assertEqual(self.adapter.retrieve(aid,authorized=True),output)
        self.assertEqual(self.fake.downloads,2)
        self.assertEqual(self.ledger.status(self.pid)["reviewed_shots"],0)

    def test_expired_batch_stops_before_checkout(self):
        now=time.time()
        config={"submitted_at":now-3600,"quota":{"observed_at":now-3600,"free_seconds":2000},
                "timeout_seconds":1800,"required_seconds":1227}
        run=subprocess.run([sys.executable,"-c",adapter._script(config,{})],
                           capture_output=True,text=True,timeout=10)
        self.assertNotEqual(run.returncode,0)
        self.assertIn("Queue or setup delay exhausted free budget",run.stderr)

    def test_missing_cache_never_consumes_intent(self):
        self.fake.cache_ready=False
        with self.assertRaisesRegex(ValueError,"Incomplete model cache"):
            self.submit()
        self.assertEqual(self.fake.pushes,0)
        self.assertEqual(self.ledger.status(self.pid)["attempts"],[])

    def test_mounted_bundle_no_inline_bytes_and_hash_manifest(self):
        result=self.submit(bundle_dataset="example/inputs",
                           bundle_mount="/kaggle/input/datasets/example/inputs/chapter-1")
        self.assertEqual(result["action"],"MONITOR")
        self.assertEqual(self.fake.meta["dataset_sources"],["example/approved-cache","example/inputs"])
        _,files=adapter._bundle_payload(self.root/"bundle")
        self.assertEqual(self.fake.bundle_inventory[2],adapter._mounted_manifest(files))
        self.assertTrue(all(blob not in self.fake.script for blob in files.values()))
        self.assertIn("Mounted input hash mismatch",self.fake.script)
        self.assertLess(len(self.fake.script.encode()),adapter.MAX_SOURCE_BYTES)
        self.assertEqual(self.fake.pushes,1)

    def test_oversized_inline_holds_without_reservation(self):
        with patch.object(adapter,"MAX_SOURCE_BYTES",100):
            result=self.submit()
        self.assertEqual(result["action"],"HOLD_SOURCE_TOO_LARGE")
        self.assertEqual(self.fake.pushes,0)
        self.assertEqual(self.ledger.status(self.pid)["attempts"],[])

    def test_mounted_input_inventory_exact_nested_prefix(self):
        cli=adapter.CLI()
        files={"job.json":{"size":9},"graph.json":{"size":12}}
        rows="name,size\nchapter-1/job.json,9\nchapter-1/graph.json,12\n"
        with patch.object(cli,"_call",return_value=rows):
            self.assertTrue(cli.bundle_preflight("example/inputs","/kaggle/input/inputs/chapter-1",files)["reported_sizes_verified"])
        with patch.object(cli,"_call",return_value=rows.replace(",12",",10")):
            with self.assertRaisesRegex(ValueError,"size mismatch"):
                cli.bundle_preflight("example/inputs","/kaggle/input/inputs/chapter-1",files)

    def test_provider_diagnostic_never_leaks_raw_message(self):
        cli=adapter.CLI()
        p=subprocess.CompletedProcess([],1,"", "An error occurred while committing kernel: The kernel source must be less than 1 megabytes in size. SECRET_TOKEN")
        with patch.object(adapter.shutil,"which",return_value="kaggle"),patch.object(adapter.subprocess,"run",return_value=p):
            with self.assertRaises(adapter.ProviderError) as cm:
                cli.push(self.root,1000)
        self.assertEqual(cm.exception.category,"SOURCE_LIMIT")
        self.assertNotIn("SECRET_TOKEN",str(cm.exception))

    def test_read_only_cache_inventory(self):
        cli=adapter.CLI()
        sizes=adapter.restore.WEIGHT_SIZES
        names=list(sizes)
        data="name,size,creationDate\n"+"".join(f"{n},{sizes[n]},2026-12-29\n" for n in names)
        with patch.object(cli,"_call",return_value=data) as call:
            result=cli.cache_preflight("example/approved-cache","/kaggle/input/approved-cache")
            self.assertEqual(result["expected_files"],5)
            self.assertEqual(result["reported_bytes"],39689918812)
            self.assertTrue(result["reported_sizes_verified"])
            self.assertFalse(result["bytes_verified"])
            self.assertFalse(result["gpu_started"])
            call.assert_called_once_with("datasets","files","example/approved-cache","--csv","--page-size","200")
        with patch.object(cli,"_call",return_value=f"name,size\n{names[0]},{sizes[names[0]]}\n"):
            with self.assertRaisesRegex(ValueError,"Incomplete"):
                cli.cache_preflight("example/approved-cache","/kaggle/input/approved-cache")

    def test_inventory_accepts_only_known_leading_upgrade_warning(self):
        cli=adapter.CLI()
        sizes=adapter.restore.WEIGHT_SIZES
        warning=("Warning: Looks like you're using an outdated `kaggle` version "
                 "(installed: 2.0.2), please consider upgrading to the latest version (2.2.6)")
        for status in ("CANCELLED","CANCELED","CANCEL_ACKNOWLEDGED"):
            output=warning+'\nowner/job/1 has status "KernelWorkerStatus.'+status+'"'
            with patch.object(cli,"call",return_value=output):
                self.assertEqual(cli.status("owner/job/1"),"cancelled")
        data="name,size,creationDate\n"+"".join(f"{n},{z},2026-12-29\n" for n,z in sizes.items())
        for newline in ("\n","\r\n"):
            with self.subTest(newline=newline), patch.object(cli,"_call",return_value=warning+newline+data):
                result=cli.cache_preflight("example/approved-cache","/kaggle/input/approved-cache")
                self.assertEqual(result["reported_bytes"],39689918812)
                self.assertTrue(result["reported_sizes_verified"])
                self.assertFalse(result["bytes_verified"])
                self.assertFalse(result["gpu_started"])
        for preamble in ("Error: access denied\n", "Warning: unexpected error\n",warning+"\n"+warning+"\n"):
            with self.subTest(preamble=preamble), patch.object(cli,"_call",return_value=preamble+data):
                with self.assertRaisesRegex(RuntimeError,"Unrecognized"):
                    cli.cache_preflight("example/approved-cache","/kaggle/input/approved-cache")
        with patch.object(cli,"_call",return_value=warning+"\n"+data.replace(str(next(iter(sizes.values()))),"1",1)):
            with self.assertRaisesRegex(ValueError,"size mismatch"):
                cli.cache_preflight("example/approved-cache","/kaggle/input/approved-cache")

    def test_cache_inventory_rejects_wrong_or_missing_sizes(self):
        cli=adapter.CLI()
        sizes=adapter.restore.WEIGHT_SIZES
        name=next(iter(sizes))
        data="name,size,creationDate\n"+"".join(f"{n},{sizes[n]},2026-12-29\n" for n in sizes)
        for bad in ("unknown","21 GB",str(sizes[name]-1),"", "-1"):
            with self.subTest(size=bad), patch.object(cli,"_call",return_value=data.replace(f"{name},{sizes[name]},",f"{name},{bad},",1)):
                with self.assertRaisesRegex(ValueError,"size mismatch"):
                    cli.cache_preflight("example/approved-cache","/kaggle/input/approved-cache")
        for header in ("name,creationDate","name,size,size"):
            with self.subTest(header=header), patch.object(cli,"_call",return_value=header+"\n"):
                with self.assertRaisesRegex(RuntimeError,"Unrecognized"):
                    cli.cache_preflight("example/approved-cache","/kaggle/input/approved-cache")
        with patch.object(cli,"_call",return_value=data+f"{name},{sizes[name]},2026-12-29\n"):
            with self.assertRaisesRegex(ValueError,"ambiguous"):
                cli.cache_preflight("example/approved-cache","/kaggle/input/approved-cache")

    def test_cache_inventory_honors_explicit_nested_mount(self):
        cli=adapter.CLI()
        sizes=adapter.restore.WEIGHT_SIZES
        data="name,size,creationDate\n"+"".join(f"models/{n},{z},2026-12-29\n" for n,z in sizes.items())
        with patch.object(cli,"_call",return_value=data):
            result=cli.cache_preflight("example/approved-cache","/kaggle/input/datasets/example/approved-cache/models")
            self.assertTrue(result["reported_sizes_verified"])
            with self.assertRaisesRegex(ValueError,"Incomplete"):
                cli.cache_preflight("example/approved-cache","/kaggle/input/approved-cache")

    def test_cli_exact_commands_and_fail_closed_parse(self):
        cli=adapter.CLI()
        ref="example/creator-shot-test/1"
        with patch.object(cli,"call",return_value=ref+' has status "KernelWorkerStatus.COMPLETE"') as c:
            self.assertEqual(cli.status(ref),"succeeded")
            c.assert_called_once_with("status",ref)
        with patch.object(cli,"call",return_value="Kernel version 2 successfully pushed"):
            with self.assertRaises(RuntimeError):cli.push(self.root,1000)
        with patch.object(cli,"call",return_value="unexpected"):
            self.assertEqual(cli.status(ref),"unknown")


if __name__=="__main__":
    unittest.main()
