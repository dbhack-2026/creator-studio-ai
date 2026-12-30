import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from creator_studio import kaggle_state_checkpoint as checkpoint, ltx25_ledger as ledger

class CheckpointTests(unittest.TestCase):
    def test_preserve_existing_histories_without_media(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_VIDEO_ROOT":tmp+"/video"}):
            root=Path(tmp)/"root"; ledger.Ledger(root)
            nested=root/("validation-"+"a"*40); ledger.Ledger(nested)
            (root/"story.json").write_text("{}")
            (root/"clip.mp4").write_bytes(b"not uploaded")
            (root/"private-video").mkdir(); (root/"private-video"/"manifest.json").write_text("{}")
            stage=Path(tmp)/"stage"; result=checkpoint.build(root,stage)
            self.assertEqual(len(result["ledgers"]),2)
            self.assertFalse(result["dispatch_authorized"])
            with zipfile.ZipFile(stage/checkpoint.ARCHIVE) as z:
                self.assertIn("jobs.sqlite3",z.namelist())
                self.assertIn(nested.name+"/jobs.sqlite3",z.namelist())
                self.assertFalse(any("mp4" in name or "private-video/" in name for name in z.namelist()))
            self.assertEqual(json.loads((stage/checkpoint.MANIFEST).read_text()), result)
    def test_missing_source_never_creates_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"missing"; stage=Path(tmp)/"stage"
            with self.assertRaises(FileNotFoundError): checkpoint.build(root,stage)
            self.assertFalse(root.exists())
    def test_secret_rejected(self):
        with patch.dict(os.environ,{"KAGGLE_API_TOKEN":"fake-test-token"}):
            with self.assertRaises(ValueError): checkpoint._check_content(b"fake-test-token")
    def test_cap_stops(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_VIDEO_ROOT":tmp+"/video"}):
            root=Path(tmp)/"root"; ledger.Ledger(root)
            with patch.object(checkpoint,"MAX_BYTES",1024), self.assertRaises(ValueError):
                checkpoint.build(root,Path(tmp)/"stage")

if __name__=="__main__": unittest.main()
