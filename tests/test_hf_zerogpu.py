import hashlib
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from creator_studio import hf_zerogpu as hf


def info():
    return {"named_endpoints":{"/run":{"parameters":[{"parameter_name":n} for n in hf.NAMES],
                                      "returns":[{}, {}, {}, {}]}}}


class FakeTransport:
    def __init__(self, fail=False):
        self.paths=[]
        self.fail=fail

    def request(self,path,body=None,content_type=None,timeout=30):
        self.paths.append(path)
        if path=="/gradio_api/info":
            return json.dumps(info()).encode()
        if path=="/gradio_api/upload":
            return b'["/tmp/gradio/anchor.png"]'
        if path=="/gradio_api/call/v2/run":
            if self.fail:
                raise TimeoutError("unknown outcome")
            params=json.loads(body)
            assert params["do_enhance"] is False and params["randomize_seed"] is False
            return b'{"event_id":"valid-event-id-1"}'
        return b'event: complete\ndata: [{"video":{"url":"https://example.invalid/clip.mp4"}},"prompt",42,"49 frames"]\n\n'


class HFTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        anchor=self.root/"anchor.png"
        anchor.write_bytes(b"fake test image")
        self.plan={"job_sha256":"a"*64,"anchor_sha256":hashlib.sha256(anchor.read_bytes()).hexdigest(),
                   "anchor":str(anchor),"required_quota_seconds":170,
                   "parameters":{"do_enhance":False,"randomize_seed":False}}
        self.obs={"account_tier":"free","zero_out_of_pocket_verified":True,
                  "evaluation_permitted":True,"evidence":"verified account quota",
                  "remaining_seconds":300,"observed_at":time.time()}

    def tearDown(self):
        self.tmp.cleanup()

    def test_schema_drift_blocks(self):
        self.assertEqual(len(hf.schema_fingerprint(info())),64)
        bad=info()
        bad["named_endpoints"]["/run"]["parameters"].pop()
        with self.assertRaises(ValueError):
            hf.schema_fingerprint(bad)

    def test_free_quota_fails_closed(self):
        for changes in ({"account_tier":"pro"},{"remaining_seconds":169},
                        {"observed_at":time.time()-301},{"zero_out_of_pocket_verified":False},
                        {"evaluation_permitted":False}):
            with self.assertRaises(ValueError):
                hf.validate_quota(self.plan,{**self.obs,**changes},time.time())

    def test_no_upload_without_consent(self):
        t=FakeTransport()
        with self.assertRaises(ValueError):
            hf.submit_evaluation("unused",self.root/"ledger",self.obs,t)
        self.assertEqual(t.paths,[])

    def test_exact_one_submit_and_poll(self):
        t=FakeTransport()
        with patch.object(hf,"plan",return_value=self.plan):
            a=hf.submit_evaluation("unused",self.root/"ledger",self.obs,t,confirm_upload=True)
            self.assertEqual(a["status"],"submitted")
            self.assertFalse(a["production_eligible"])
            with self.assertRaises(FileExistsError):
                hf.submit_evaluation("unused",self.root/"ledger",self.obs,t,confirm_upload=True)
        self.assertEqual(t.paths.count("/gradio_api/call/v2/run"),1)
        r=hf.read_event(self.root/"ledger"/self.plan["job_sha256"]/"receipt.json",t)
        self.assertEqual(r["status"],"result_unverified")
        self.assertFalse(r["production_eligible"])

    def test_timeout_holds_duplicate(self):
        t=FakeTransport(fail=True)
        with patch.object(hf,"plan",return_value=self.plan):
            with self.assertRaises(TimeoutError):
                hf.submit_evaluation("unused",self.root/"ledger",self.obs,t,confirm_upload=True)
            receipt=self.root/"ledger"/self.plan["job_sha256"]/"receipt.json"
            self.assertEqual(json.loads(receipt.read_text())["status"],"submission_unknown")
            with self.assertRaises(FileExistsError):
                hf.submit_evaluation("unused",self.root/"ledger",self.obs,t,confirm_upload=True)
        self.assertEqual(t.paths.count("/gradio_api/call/v2/run"),1)

    def test_no_external_origin_or_unknown_route(self):
        t=hf.Transport("hf_fake_unit_test")
        with self.assertRaises(ValueError):
            t.request("https://example.invalid")
        with self.assertRaises(ValueError):
            t.request("/gradio_api/call/other")


if __name__=="__main__":
    unittest.main()
