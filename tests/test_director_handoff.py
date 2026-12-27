import base64
import hashlib
import io
import os
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch
from creator_studio.narration_asset import stage, stage_base64, load
from creator_studio.director_client import write_review

class HandoffTests(unittest.TestCase):
    def wav(self, silent=False):
        b=io.BytesIO()
        with wave.open(b,"wb") as w:
            w.setparams((1,2,24000,0,"NONE","not compressed"))
            w.writeframes((b"\0\0" if silent else b"\x01\x02")*24000)
        return b.getvalue()

    def test_narration_staging_content_addressed_and_provenance(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_NARRATION_ROOT":d}):
            raw=self.wav()
            chunks=[{"text":"First line.","samples":12000},{"text":"Second line.","samples":12000}]
            a=stage_base64(base64.b64encode(raw).decode(),"First line. Second line.",origin="chatgpt_generated",chunks=chunks)
            self.assertEqual(a["file"],hashlib.sha256(raw).hexdigest()+".wav")
            self.assertEqual(a,stage(raw,"First line. Second line.",origin="chatgpt_generated",chunks=chunks))
            timing,evidence=load(a,"First line. Second line.",Path(d)/"snapshot.wav")
            self.assertEqual(timing,[("First line.",.5),("Second line.",.5)])
            self.assertEqual(evidence["source"],"chatgpt_generated_wav")
            self.assertFalse(evidence["spoken_text_verified"])
            with self.assertRaises(ValueError):stage(raw,"Wrong text",chunks=chunks)
            with self.assertRaises(ValueError):stage(self.wav(True),"Silent")
            with self.assertRaises(ValueError):stage_base64("@@@","Bad")
            (Path(d)/a["file"]).unlink()
            (Path(d)/a["file"]).symlink_to(Path(d)/"snapshot.wav")
            with self.assertRaises(ValueError):stage(raw,"Test")
            with patch.dict(os.environ,{"CREATOR_CLOUD":"1"}):
                with self.assertRaises(ValueError):stage(raw,"Test")

    def test_review_bundle_integrity_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            data=b"fixture transport bytes"
            packet={"project_id":"abc","scene_id":"s","review_mp4_base64":base64.b64encode(data).decode(),
                    "proxy_sha256":hashlib.sha256(data).hexdigest(),"video_sha256":"f"*64}
            p=Path(d)/"review"
            with patch("creator_studio.orchestrator.review_request",return_value=dict(packet)):
                self.assertEqual(write_review("abc",p,"s")["scene_id"],"s")
                self.assertEqual((p/"review.mp4").read_bytes(),data)
                self.assertNotIn("review_mp4_base64",(p/"review.json").read_text())
                with self.assertRaises(ValueError):write_review("abc",p,"s")
            with patch("creator_studio.orchestrator.review_request",return_value={**packet,"proxy_sha256":"0"*64}):
                with self.assertRaises(ValueError):write_review("abc",Path(d)/"bad","s")
