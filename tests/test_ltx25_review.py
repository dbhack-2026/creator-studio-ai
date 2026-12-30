import copy
import json
import unittest

from PIL import Image
from creator_studio import ltx25_review as review, ltx25_flow as flow
import test_kaggle_ltx25_adapter as fixtures


def response(report):
    return {"evidence_sha256":report["evidence_sha256"],"job_sha256":report["job_sha256"],
            "source_sha256":report["source_sha256"],"checks":{k:"pass" for k in review.CHECKS},
            "observed_frames":[0,24,47],"reviewed_motion":True,
            "evidence":"Synthetic fixture: cart rolls smoothly across the station."}


class Measurements(unittest.TestCase):
    def test_frozen_and_flash(self):
        a = Image.new("RGB",review.SIZE,"#404040")
        b = Image.new("RGB",review.SIZE,"#c0c0c0")
        frames = [a]*49
        self.assertIn("near_static_half_second",review.measurements(frames,a)["warnings"])
        frames[17]=b
        result=review.measurements(frames,a)
        self.assertEqual(result["global_flash_frame_indices"],[17])
        self.assertIn("rapid_global_luma_reversal",result["warnings"])
        self.assertIn("large_anchor_to_first_frame_change",review.measurements(frames,b)["warnings"])

    def test_evidence_binding_and_uncertain(self):
        report={"evidence_sha256":"e","job_sha256":"j","source_sha256":"s","metrics":{"warnings":[]}}
        r=response(report)
        self.assertEqual(review.evaluate(report,r),"ACCEPTED")
        for key in ("source_sha256","evidence_sha256","job_sha256"):
            bad=copy.deepcopy(r);bad[key]="wrong"
            with self.assertRaises(ValueError):review.evaluate(report,bad)
        bad=copy.deepcopy(r);bad["checks"]["action_completion"]="uncertain"
        self.assertEqual(review.evaluate(report,bad),"HOLD_FOR_EDITORIAL_REVIEW")
        bad["checks"]["action_completion"]="fail"
        self.assertEqual(review.evaluate(report,bad),"REJECTED")
        report["metrics"]["warnings"]=["flash"]
        self.assertEqual(review.evaluate(report,r),"HOLD_FOR_EDITORIAL_REVIEW")
        r["reviewed_motion"]=False
        with self.assertRaises(ValueError):review.evaluate(report,r)


class ReviewFlow(unittest.TestCase):
    setUp=fixtures.AdapterTests.setUp
    submit=fixtures.AdapterTests.submit

    def test_real_retrieval_review_and_resume(self):
        self.fake.aid=self.submit()["attempt_id"]
        self.fake.state="succeeded"
        output=flow.advance(self.adapter,self.pid,read_provider=True)
        report=json.loads((self.root/output["quality_evidence"]).read_text())
        self.assertFalse(report["automatic_approval"])
        self.assertTrue((self.root/output["contact_sheet"]).is_file())
        self.assertEqual(self.ledger.status(self.pid)["reviewed_shots"],0)
        r=response(report)
        r["checks"]["action_completion"]="uncertain"
        p=self.root/"response.json";p.write_text(json.dumps(r))
        out=flow.advance(self.adapter,self.pid,read_provider=True,review_response=p.name)
        self.assertEqual(out["action"],"HOLD_FOR_EDITORIAL_REVIEW")
        self.assertEqual(self.ledger.status(self.pid)["reviewed_shots"],0)
        r["checks"]["action_completion"]="pass";p.write_text(json.dumps(r))
        out=flow.advance(self.adapter,self.pid,read_provider=True,review_response=p.name)
        self.assertEqual(out["action"],"SHOT_ACCEPTED")
        self.assertEqual(self.ledger.status(self.pid)["reviewed_shots"],1)
        self.assertEqual((self.fake.downloads,self.fake.pushes),(1,1))
