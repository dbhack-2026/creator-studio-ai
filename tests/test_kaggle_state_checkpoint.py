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

    def test_access_denied_does_not_create(self):
        from creator_studio.kaggle_ltx25_adapter import ProviderError, CLI
        from unittest.mock import Mock
        cli=Mock(spec=CLI)
        cli._without_notice.side_effect=CLI._without_notice
        cli._call.side_effect=["ref\nvipinborkar/creator-cache\n",ProviderError("ACCESS_DENIED")]
        with self.assertRaises(ProviderError): checkpoint.create_once("unused","vipinborkar",cli)
        self.assertEqual(cli._call.call_count,2)
        self.assertFalse(any("create" in args.args for args in cli._call.call_args_list))

    def test_existing_dataset_never_overwrites(self):
        from creator_studio.kaggle_ltx25_adapter import CLI
        from unittest.mock import Mock
        cli=Mock(spec=CLI)
        cli._without_notice.side_effect=CLI._without_notice
        cli._call.return_value="ref\nvipinborkar/"+checkpoint.SLUG+"\n"
        with self.assertRaises(ValueError): checkpoint.create_once("unused","vipinborkar",cli)
        self.assertEqual(cli._call.call_count,1)

if __name__=="__main__": unittest.main()
