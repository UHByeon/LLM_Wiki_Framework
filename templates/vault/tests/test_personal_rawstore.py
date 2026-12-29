"""Synthetic end-to-end and failure regression tests (no actual operator data)."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"system/tools"))
from wiki_rawstore import RawStore, initialize as raw_init
from wiki_personal import Personal, initialize as personal_init
from wiki_local import regular, publish
from wiki_intake import Intake
from wiki_store import Store, StoreError

class Extensions(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve()
        self.vault = self.base / "vault"
        # Create only test inputs. Never duplicate an operator's live Vault, Git history or approval database.
        vault = self.vault
        for domain in ("llm_wiki_knowledge", "llm_wiki_project"):
            for area in ("raw", "wiki", "project"):
                (vault / domain / area).mkdir(parents=True)
        (vault / "system").mkdir()
        (vault / "system/vault-structure-version.txt").write_bytes(b"1.0.0\n")
        (vault / ".gitignore").write_bytes(b".wiki-runtime/\n")
        (vault / "system/projects.json").write_bytes(b'{"projects":{"example-project":"Contributor"}}\n')
        (vault / "AGENTS.md").write_bytes(b"# Synthetic test guide\n")
        (vault / "README.md").write_bytes(b"# Synthetic test notes\n")
        self.raw=self.base/"raw"; self.raw.mkdir(mode=0o700); raw_init(self.raw)
        self.private=self.base/"personal"; self.private.mkdir(mode=0o700); personal_init(self.private)
        self.store=RawStore(self.raw)
    def source(self,name,text):
        p=self.base/name
        p.write_bytes(text if isinstance(text,bytes) else text.encode())
        return p
    def test_dedup_aliases_and_cross_domain(self):
        a=self.source("a.md","# 동일 원문\n"); b=self.source("b.txt",a.read_bytes())
        first=self.store.ingest(a,self.vault,"knowledge")
        self.assertEqual(first["status"],"complete")
        self.assertEqual(self.store.ingest(b,self.vault,"knowledge")["duplicate"],True)
        self.assertEqual(self.store.ingest(a,self.private,"personal")["status"],"already-routed")
        self.assertEqual(len(self.store.catalog()),1)
        self.assertEqual(self.store.catalog()[0]["file_names"],["a.md","b.txt"])
        self.assertEqual(len(self.store.inventory(self.vault)),1)
        self.assertFalse(self.store.inventory(self.private))
        c=self.source("c.txt","# 동일 원문\r\n")
        self.assertEqual(self.store.ingest(c,self.vault,"project","example-project")["status"],"equivalent-text")
        self.assertEqual(len(self.store.catalog()),2)
    def test_full_long_md_and_project_metadata(self):
        text="# 합성\n"+"abcde\n"*16000+"LAST UNIQUE END"
        record=self.store.ingest(self.source("long.md",text),self.vault,"project","example-project")
        folder=self.vault/record["relative"]; m=json.loads((folder/"manifest.json").read_text())
        self.assertEqual("".join((folder/n).read_text() for n in m["part_order"]),text)
        output=self.base/"full-extraction.md"
        self.store.assemble(self.vault,record["sha256"],output)
        self.assertEqual(output.read_text(),text)
        intake=Intake(self.vault); scope="llm_wiki_project/raw"
        intake.configure("local",scope,True)
        self.assertEqual(intake.scan("local",scope),record["parts"])
        self.assertEqual(intake.process()["proposed"],record["parts"])
        candidates=Store(self.vault).candidates()
        self.assertTrue(all(c["metadata"]["project"]=="example-project" and c["metadata"]["original_sha256"]==record["sha256"] for c in candidates))
        (folder/"manifest.json").write_text("{}")
        self.assertTrue(all(c["status"]=="stale" for c in Store(self.vault).candidates()))
    def test_disk_failure_resume_and_no_partial_approval(self):
        src=self.source("large.md","data x\n"*10000)
        import wiki_rawstore
        original=wiki_rawstore.publish
        def fail(path,data):
            if path.name=="part-0002.md": raise OSError("synthetic disk full")
            return original(path,data)
        with patch("wiki_rawstore.publish",side_effect=fail), self.assertRaises(OSError):
            self.store.ingest(src,self.vault,"knowledge")
        intake=Intake(self.vault); scope="llm_wiki_knowledge/raw"; intake.configure("local",scope,True)
        self.assertEqual(intake.scan("local",scope),0)
        path=next((self.vault/scope/"imports").rglob("part-0001.md")).relative_to(self.vault).as_posix()
        with self.assertRaises(StoreError):
            Store(self.vault).submit(path,"llm_wiki_knowledge/wiki/test.md","title","draft")
        result=self.store.ingest(src,self.vault,"knowledge")
        self.assertEqual(result["status"],"complete")
        self.assertEqual(intake.scan("local",scope),result["parts"])
    def test_integrity_and_missing_catalog(self):
        src=self.source("a.md","first")
        result=self.store.ingest(src,self.vault,"knowledge")
        folder=self.vault/result["relative"]
        (folder/"part-0001.md").write_text("edited")
        with self.assertRaises(ValueError): self.store.ingest(src,self.vault,"knowledge")
        self.assertEqual((folder/"part-0001.md").read_text(),"edited")
        self.store.path.unlink()
        with self.assertRaises(ValueError): RawStore(self.raw)
        with self.assertRaises(ValueError): self.store.ingest(src,self.vault,"project","example-project")
    def test_symlink_hardlink_and_other_disk(self):
        src=self.source("a.md","first")
        symlink=self.base/"link.md"; symlink.symlink_to(src)
        with self.assertRaises((OSError,ValueError)): self.store.preserve(symlink)
        hard=self.base/"hard.md"; os.link(src,hard)
        with self.assertRaises(ValueError): self.store.preserve(src)
        folder=self.base/"outside"; folder.mkdir()
        link=self.base/"folder"; link.symlink_to(folder,target_is_directory=True)
        with self.assertRaises((OSError,ValueError)): publish(link/"probe.md",b"x")
        self.assertFalse((folder/"probe.md").exists())
        other=self.base/"other"; other.mkdir(); raw_init(other)
        with self.assertRaises(ValueError): RawStore(other,expected_id=self.store.id)
    def test_interrupted_hardlink_recovery_and_nested_rejection(self):
        src=self.source("a.md","first")
        sha=hashlib.sha256(src.read_bytes()).hexdigest()
        folder=self.store.object_path(sha,create=True)
        staged=self.store.private/".object-synthetic"
        staged.write_bytes(src.read_bytes()); os.link(staged,folder)
        with self.assertRaises(ValueError): self.store.preserve(src)
        self.assertEqual(self.store.recover_object(sha)["status"],"recovered")
        self.assertFalse(staged.exists())
        self.assertEqual(self.store.ingest(src,self.vault,"knowledge")["status"],"complete")
        malformed=self.vault/"llm_wiki_knowledge/raw/imports"/("1"*64)/"nested"
        malformed.mkdir(parents=True); (malformed/"part-0001.md").write_text("unsafe")
        intake=Intake(self.vault); scope="llm_wiki_knowledge/raw"; intake.configure("local",scope,True)
        with self.assertRaises(ValueError): intake.scan("local",scope)
    def test_legacy_profile_preserved_when_personal_registered(self):
        import doctor
        from wiki_profile import update_profile,read_profile
        setting=self.base/"settings.json"
        before=update_profile(self.vault,{"goals":["legacy"]})
        doctor.write_settings(setting,{"version":1,"frameworks":{},"vaults":{str(self.vault):str(self.raw)},
            "personal":{str(self.vault):{"path":str(self.private),"id":Personal(self.private).id}}})
        with patch("doctor.settings_file",return_value=setting):
            with self.assertRaises(ValueError): update_profile(self.vault,{"goals":["wrong"]})
            self.assertEqual(read_profile(self.vault),before)

    def test_concurrent_identical_source(self):
        src=self.source("a.md","first")
        def ingest(_): return self.store.ingest(src,self.vault,"knowledge")
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(ingest,range(8)))
        self.assertTrue(all(r["status"]=="complete" for r in results))
        self.assertEqual(len(self.store.catalog()),1)
        self.assertEqual(len(self.store.inventory(self.vault)),1)
    def test_personal_approval_conflict_revert_and_budget(self):
        p=Personal(self.private); k="goals.career"
        a=p.propose(k,"A","example-project","record:1")
        b=p.propose(k,"A","other","record:2")
        self.assertEqual(a["id"],b["id"])
        self.assertEqual(json.loads(p.context("example-project"))["facts"],{})
        p.grant("example-project",k,True); p.decide(a["id"],"approve")
        self.assertEqual(json.loads(p.context("example-project"))["facts"],{k:"A"})
        self.assertEqual(json.loads(p.context("other"))["facts"],{})
        b=p.propose(k,"B","example-project","record:3")
        c=p.propose(k,"C","example-project","record:4")
        p.decide(b["id"],"approve")
        with self.assertRaises(ValueError): p.decide(c["id"],"approve")
        restore=p.propose(k,"A","example-project","record:1")
        self.assertNotEqual(restore["id"],a["id"])
        p.decide(restore["id"],"approve")
        p.forget(k)
        self.assertEqual(json.loads(p.context("example-project"))["facts"],{})
        p.decide(p.propose(k,"A","example-project","record:1")["id"],"approve")
        p.grant("example-project",k,False)
        self.assertEqual(json.loads(p.context("example-project"))["facts"],{})
        long="가"*320; key="goals.long"
        p.decide(p.propose(key,long,"example-project","record:5")["id"],"approve")
        p.grant("example-project",key,True)
        self.assertLessEqual(len(p.context("example-project",budget=128).encode())+1,128)
    @unittest.skipUnless(shutil.which("pdfinfo") and shutil.which("pdftotext"),"Poppler needed")
    def test_pdf_all_pages_and_scan_review(self):
        # Construct self-contained valid synthetic PDF, no external fixture or optional library.
        def pdf(page_count):
            objects=[b"<< /Type /Catalog /Pages 2 0 R >>",b"",b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
            ids=[]
            for n in range(1,page_count+1):
                index=len(objects)+1; ids.append(f"{index} 0 R")
                stream=f"BT /F1 14 Tf 50 700 Td (SYNTHETIC PAGE {n:03d}) Tj ET".encode()
                objects += [f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents {index+1} 0 R >>".encode(),
                            f"<< /Length {len(stream)} >>\nstream\n".encode()+stream+b"\nendstream"]
            objects[1]=f"<< /Type /Pages /Count {page_count} /Kids [{' '.join(ids)}] >>".encode()
            buf=b"%PDF-1.4\n"; offsets=[0]
            for i,obj in enumerate(objects,1):
                offsets.append(len(buf)); buf+=f"{i} 0 obj\n".encode()+obj+b"\nendobj\n"
            start=len(buf)
            return buf+f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode()+b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets[1:])+f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()
        src=self.source("full.pdf",pdf(21))
        r=self.store.ingest(src,self.vault,"knowledge")
        self.assertEqual(r["extraction"]["pages_processed"],21)
        text="".join(p.read_text() for p in sorted((self.vault/r["relative"]).glob("*.md")))
        self.assertIn("SYNTHETIC PAGE 021",text)
        self.assertEqual(r["extraction"]["pages_total"],21)
        bad=self.source("fake.pdf",b"%PDF broken")
        with self.assertRaises((ValueError,subprocess.SubprocessError)): self.store.ingest(bad,self.vault,"knowledge")
        self.assertEqual(len(self.store.inventory(self.vault)),1)
        self.assertEqual(len(self.store.catalog()),2)
