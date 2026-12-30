import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from creator_studio import kaggle_state_checkpoint as checkpoint, kaggle_state_restore as restore, ltx25_ledger as ledger


class RestoreTests(unittest.TestCase):
    def setUp(self):
        self.work=tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.base=Path(self.work.name)
        root=self.base/'original'
        with patch.dict(os.environ,{'CREATOR_CLOUD':'0','CREATOR_VIDEO_ROOT':str(self.base/'video')}):
            ledger.Ledger(root)
            ledger.Ledger(root/('validation-'+'a'*40))
        (root/'story.json').write_text('{}')
        stage=self.base/'stage'
        checkpoint.build(root,stage)
        self.source=self.base/'dataset'; self.source.mkdir()
        tree=self.source/'controller-state'; tree.mkdir()
        with zipfile.ZipFile(stage/checkpoint.ARCHIVE) as archive:
            archive.extractall(tree)
        self.manifest=self.source/checkpoint.MANIFEST
        self.manifest.write_bytes((stage/checkpoint.MANIFEST).read_bytes())
        self.dest=self.base/'restore'

    def recover(self, pin=None):
        return restore.restore_extracted(self.source,self.dest,manifest_sha256=pin or hashlib.sha256(self.manifest.read_bytes()).hexdigest())

    def test_success_preserves_both_ledgers_and_no_authorization(self):
        report=self.recover()
        self.assertEqual(report['ledger_count'],2)
        self.assertFalse(report['dispatch_authorized'])
        self.assertEqual(self.dest.stat().st_mode&0o777,0o700)
        self.assertEqual((self.dest/'jobs.sqlite3').stat().st_mode&0o777,0o600)
        self.assertTrue((self.dest/('validation-'+'a'*40)/'jobs.sqlite3').is_file())
        self.assertFalse((self.dest/'owner-policy.json').exists())
        with self.assertRaises(ValueError): self.recover()

    def test_pin_mismatch(self):
        with self.assertRaises(ValueError): self.recover('0'*64)
        self.assertFalse(self.dest.exists())

    def test_tampered_entry(self):
        (self.source/'controller-state'/'story.json').write_text('[]')
        with self.assertRaises(ValueError): self.recover()
        self.assertFalse(self.dest.exists())

    def test_missing_file(self):
        (self.source/'controller-state'/'story.json').unlink()
        with self.assertRaises(ValueError): self.recover()
        self.assertFalse(self.dest.exists())

    def test_extra_file(self):
        (self.source/'controller-state'/'video.mp4').write_bytes(b'no')
        with self.assertRaises(ValueError): self.recover()
        self.assertFalse(self.dest.exists())

    def test_symlink_rejected(self):
        p=self.source/'controller-state'/'story.json'; p.unlink(); p.symlink_to(self.manifest)
        with self.assertRaises(ValueError): self.recover()
        self.assertFalse(self.dest.exists())

    def test_invalid_ledger_count_fails_without_partial_restore(self):
        m=json.loads(self.manifest.read_bytes()); m['ledgers'][0]['attempts']=1; self.manifest.write_text(json.dumps(m))
        with self.assertRaises(ValueError): self.recover()
        self.assertFalse(self.dest.exists())

    def test_manifest_dispatch_flag_never_accepted(self):
        m=json.loads(self.manifest.read_bytes()); m['dispatch_authorized']=True; self.manifest.write_text(json.dumps(m))
        with self.assertRaises(ValueError): self.recover()
        self.assertFalse(self.dest.exists())

    def test_traversal_rejected(self):
        m=json.loads(self.manifest.read_bytes()); m['entries']['../story.json']=m['entries'].pop('story.json'); self.manifest.write_text(json.dumps(m))
        with self.assertRaises(ValueError): self.recover()
        self.assertFalse(self.dest.exists())
