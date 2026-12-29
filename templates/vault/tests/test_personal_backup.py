"""Personal backup smoke/regression on local synthetic files; no account or remote access."""
from pathlib import Path
import json
import os
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"system/tools"))
from wiki_backup import (stage_bundle,verify_bundle,rebuild_selected,BackupError,due_jobs,slot,now,
                         safe_dest,private_dir,Restic)
from wiki_personal import Personal,initialize
from wiki_rawstore import RawStore,initialize as raw_init

@unittest.skipUnless(os.name=="posix","POSIX filesystem contract")
class PersonalBackup(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.base=Path(t.name).resolve()
        p=self.base/"p"; p.mkdir(mode=0o700); initialize(p); self.personal=Personal(p)
        r=self.base/"raw"; r.mkdir(mode=0o700); raw_init(r); self.store=RawStore(r)
        self.bundle=self.base/"bundle"
    def ingest(self,name,text,personal=None):
        source=self.base/name; source.write_text(text)
        return self.store.ingest(source,(personal or self.personal).root,"personal")["sha256"]
    def test_empty_selection_without_external_store(self):
        (self.personal.root/"wiki/note.md").write_text("synthetic")
        (self.personal.root/"system/.env").write_text("do not backup fixture secret")
        m=stage_bundle(self.personal,None,[],self.bundle)
        self.assertEqual(m["selected"],[])
        self.assertTrue((self.bundle/"PersonalVault/wiki/note.md").is_file())
        self.assertFalse((self.bundle/"PersonalVault/system/.env").exists())
        self.assertEqual(list((self.bundle/"originals").iterdir()),[])
        self.assertEqual(verify_bundle(self.bundle,self.personal.id),m)
    def test_selected_original_and_partial_rebuild(self):
        a=self.ingest("a.md","synthetic one")
        b=self.ingest("b.md","synthetic two")
        m=stage_bundle(self.personal,self.store,[a],self.bundle)
        self.assertEqual([x["sha256"] for x in m["selected"]],[a])
        self.assertEqual({x.name for x in (self.bundle/"originals").iterdir()},{a})
        dest=self.base/"recovered"
        rebuild_selected(self.bundle,dest)
        recovered=RawStore(dest)
        self.assertTrue(recovered.verify(self.bundle/"PersonalVault",a)["verified"])
        self.assertFalse((recovered.objects/b[:2]/b).exists())
    def test_cross_personal(self):
        other=self.base/"other"; other.mkdir(mode=0o700); initialize(other)
        a=self.ingest("a.md","foreign",Personal(other))
        with self.assertRaises(BackupError): stage_bundle(self.personal,self.store,[a],self.bundle)
    def test_link(self):
        outside=self.base/"outside"; outside.write_text("outside")
        (self.personal.root/"wiki/link.md").symlink_to(outside)
        with self.assertRaises(BackupError): stage_bundle(self.personal,None,[],self.bundle)
    def test_file_change(self):
        note=self.personal.root/"wiki/note.md"; note.write_text("before")
        stage_bundle(self.personal,None,[],self.bundle)
        (self.bundle/"PersonalVault/wiki/note.md").write_text("after")
        with self.assertRaises(BackupError): verify_bundle(self.bundle,self.personal.id)
    def test_fresh_destination(self):
        with self.assertRaises(BackupError): safe_dest(self.personal.root,[self.personal.root])
        with self.assertRaises((BackupError,ValueError)): safe_dest(self.personal.root/"new",[self.personal.root])
        self.assertEqual(safe_dest(self.base/"fresh",[self.personal.root,self.store.root]),self.base/"fresh")
    def test_schedule_only_due(self):
        t=now()
        s={"jobs":{"backup":{"completed_slot":slot("backup",t)}}}
        self.assertEqual(due_jobs(s,t),["check","restore-test"])
    def test_cache_symlink(self):
        state=self.base/"state"; state.mkdir(mode=0o700)
        outside=self.base/"outside"; outside.mkdir(mode=0o700); (state/"cache").symlink_to(outside)
        pw=self.base/"pw"; pw.write_text("synthetic-password"); pw.chmod(0o600)
        r=Restic({"remote":"fixture","personal_id":self.personal.id,"password_file":str(pw)},state)
        with patch.object(r,"preflight"), patch("wiki_backup.transport_call") as transport:
            with self.assertRaises(BackupError): r.call("check")
            transport.assert_not_called()
