"""Independent synthetic fixtures for PersonalVault backup adversarial QA."""
from __future__ import annotations
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import hashlib

ROOT=Path(__file__).resolve().parents[1]
TOOLS=ROOT/'templates/vault/system/tools'
sys.path.insert(0,str(TOOLS))
import wiki_personal as wp
import wiki_rawstore as wr
import doctor

SYNTHETIC_SECRET="fixture-no-real-credential-5a81d8"
PRIVATE_CONTENT=b"synthetic selected personal original 3fd2\n"
UNSELECTED_CONTENT=b"synthetic unselected personal original 9f80\n"
FOREIGN_CONTENT=b"synthetic foreign personal original 4a7b\n"
PROJECT_CONTENT=b"synthetic project raw secret 9de8\n"
KNOWLEDGE_CONTENT=b"synthetic knowledge raw secret 2af5\n"

def fake_restic_script(path, state):
    # Inject only deterministic synthetic transport, no external process or network.
    program='''#!/usr/bin/env python3
import json,os,sys,time,shutil,hashlib
from pathlib import Path
state=Path(STATE_DIR)
log=state/"calls.jsonl"; modefile=state/"mode.json"
args=sys.argv[1:]; cwd=Path.cwd()
mode=json.loads(modefile.read_text()) if modefile.exists() else {}
command=next((a for a in args if a in ("init","backup","restore","snapshots","check","cat","ls","tag","forget","prune","unlock","copy")),"unknown")
with log.open("a") as f: f.write(json.dumps({"argv":args,"cwd":str(cwd),"command":command,"pid":os.getpid(),"password_env":bool(os.environ.get("RESTIC_PASSWORD")),"password_command_env":bool(os.environ.get("RESTIC_PASSWORD_COMMAND")),"repository_env":os.environ.get("RESTIC_REPOSITORY")=="fixture-foreign-repository"})+"\\n")
if command=="unknown": print(("restic 0.9.6" if mode.get("old_version") else "restic 0.99.0") if "--version" in args or "version" in args else "fake unexpected command"); sys.exit(0 if "--version" in args or "version" in args else 9)
if mode.get("delay_command")==command:time.sleep(mode.get("delay",2))
if command==mode.get("fail_command"):
    print(mode.get("error","fixture backend error"),file=sys.stderr);sys.exit(mode.get("rc",1))
def opt(key, default=None):
    try: return args[args.index(key)+1]
    except: 
        return next((v[len(key)+1:] for v in args if v.startswith(key+"=")),default)
snap=state/"snapshots"; snap.mkdir(exist_ok=True)
if command=="init": print(json.dumps({"id":"0"*64,"repository":"fixture"}));sys.exit(0)
if command=="backup":
    # selected backup root can be inferred by final real directory operand.
    root=next((Path(a).resolve() for a in reversed(args) if Path(a).is_dir()),cwd)
    n=len(list(snap.iterdir()))+1
    id=hashlib.sha256(("fixture backup "+str(n)).encode()).hexdigest()
    dest=snap/id; dest.mkdir()
    shutil.copytree(root,dest/"tree",symlinks=True)
    (dest/"source.json").write_text(json.dumps(str(root)))
    tags=[args[i+1] for i,a in enumerate(args[:-1]) if a=="--tag"]
    (dest/"tags.json").write_text(json.dumps(tags))
    files={str(p.relative_to(root)):{"sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"mode":p.stat().st_mode&0o777} for p in root.rglob("*") if p.is_file() and not p.is_symlink()}
    (dest/"files.json").write_text(json.dumps(files))
    if mode.get("malformed_summary"): print('{"message_type":"summary","snapshot_id":"../foreign"}');sys.exit(0)
    if mode.get("partial") : print(json.dumps({"message_type":"summary","snapshot_id":id}));sys.exit(3)
    print(json.dumps({"message_type":"summary","snapshot_id":id,"files_new":len(files),"total_files_processed":len(files),"total_duration":1,"total_bytes_processed":sum((root/p).stat().st_size for p in files)}))
elif command=="tag":
    prev=next((a for a in args if (snap/a).is_dir() and len(a)==64),None)
    if not prev:sys.exit(4)
    directory=snap/prev
    tags=json.loads((directory/"tags.json").read_text());tags.append(opt("--add"))
    (directory/"tags.json").write_text(json.dumps(tags))
    new=hashlib.sha256((prev+" tag").encode()).hexdigest()
    directory.rename(snap/new)
elif command=="snapshots":
    selected=opt("--tag")
    rows=[]
    for p in snap.iterdir():
        tags=json.loads((p/"tags.json").read_text())
        if selected and selected not in tags: continue
        rows.append({"id":p.name,"short_id":p.name[:8],"time":"2026-12-29T12:00:00Z","paths":[json.loads((p/"source.json").read_text())],"tags":tags,"hostname":"wiki-personal"})
    print(json.dumps(rows))
elif command=="restore":
    snapshot=next((a.split(":",1)[0] for a in args if len(a.split(":",1)[0])==64 and (snap/a.split(":",1)[0]).is_dir()),None)
    if snapshot is None:sys.exit(4)
    source=snap/snapshot/"tree"
    original=Path(json.loads((snap/snapshot/"source.json").read_text()))
    target=Path(opt("--target","."))
    if mode.get("relative_restore",True):
        where=target
    else:
        where=target / str(original).lstrip("/")
    where.mkdir(parents=True,exist_ok=True)
    shutil.copytree(source,where,dirs_exist_ok=True,symlinks=True)
    if mode.get("extra_file"): (where/"unexpected-fixture.txt").write_text("extra")
    if mode.get("link"):
        (where/"escape-link").symlink_to(state/"outside.txt")
    if mode.get("tamper"):
        child=next(p for p in where.rglob("*") if p.name=="whoami.md")
        child.write_text("tampered")
    print(json.dumps({"message_type":"summary","files_restored":1}))
elif command=="check": print("no errors were found")
elif command=="cat":
    snapshot=next((a for a in args if len(a)==64 and (snap/a).is_dir()),None)
    if snapshot: print(json.dumps({"id":snapshot,"paths":[json.loads((snap/snapshot/"source.json").read_text())]}))
    else: print(json.dumps({"version":2,"id":"0"*64}))
elif command=="ls":
    snapshot=next((a for a in args if len(a)==64 and (snap/a).is_dir()),None)
    if snapshot is None:sys.exit(4)
    print(json.dumps({"struct_type":"snapshot","id":snapshot}))
    root=snap/snapshot/"tree"
    path="/bundle"
    print(json.dumps({"struct_type":"node","type":"dir","path":path}))
    for p in root.rglob("*"):
        kind="symlink" if p.is_symlink() else "dir" if p.is_dir() else "file"
        print(json.dumps({"struct_type":"node","type":kind,"path":path+"/"+str(p.relative_to(root))}))
    if mode.get("unsafe_node"):print(json.dumps({"struct_type":"node","type":"symlink","path":path+"/sneaky"}))
    if mode.get("unsafe_remote_path"):print(json.dumps({"struct_type":"node","type":"file","path":path+"/../escape"}))

else:
    print("destructive command unexpectedly called",file=sys.stderr);sys.exit(19)
'''.replace('STATE_DIR',repr(str(state)))
    path.write_text(program);path.chmod(0o700)

class Fixture(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix="personal-backup-testqa-")
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.home=self.root/"home";self.home.mkdir(mode=0o700)
        self.personal=self.root/"PersonalVault";self.personal.mkdir(0o700)
        self.foreign=self.root/"ForeignPersonalVault";self.foreign.mkdir(0o700)
        self.raw=self.root/"RawStore";self.raw.mkdir(0o700)
        self.knowledge=self.root/"KnowledgeVault";self.knowledge.mkdir(0o700)
        self.bin=self.root/"bin";self.bin.mkdir(0o700)
        self.transport=self.root/"transport";self.transport.mkdir(0o700)
        self.password=self.root/"password";self.password.write_text(SYNTHETIC_SECRET);self.password.chmod(0o600)
        self.personal_id=wp.initialize(self.personal)
        self.foreign_id=wp.initialize(self.foreign)
        self.raw_id=wr.initialize(self.raw)
        self.store=wr.RawStore(self.raw)
        (self.knowledge/"system").mkdir(0o700)
        (self.knowledge/"system/vault-structure-version.txt").write_text("1.0.0\n")
        (self.knowledge/"system/projects.json").write_text(json.dumps({"projects":{"fixture-project":"Contributor"}}))
        self.knowledge_id=wr.knowledge_id(self.knowledge,create=True)
        (self.knowledge/"llm_wiki_knowledge/raw").mkdir(parents=True)
        (self.knowledge/"llm_wiki_project/raw/inbox").mkdir(parents=True)
        self.source_personal=self.source("personal.txt",PRIVATE_CONTENT)
        self.source_unselected=self.source("unselected.txt",UNSELECTED_CONTENT)
        self.source_foreign=self.source("foreign.txt",FOREIGN_CONTENT)
        self.source_project=self.source("project.txt",PROJECT_CONTENT)
        self.source_knowledge=self.source("knowledge.txt",KNOWLEDGE_CONTENT)
        self.digest=self.store.ingest(self.source_personal,self.personal,"personal")["sha256"]
        self.unselected=self.store.ingest(self.source_unselected,self.personal,"personal")["sha256"]
        self.foreign_digest=self.store.ingest(self.source_foreign,self.foreign,"personal")["sha256"]
        self.project_digest=self.store.ingest(self.source_project,self.knowledge,"project","fixture-project")["sha256"]
        self.knowledge_digest=self.store.ingest(self.source_knowledge,self.knowledge,"knowledge")["sha256"]
        self.orphan=self.store.preserve(self.source("orphan.txt",b"unrouted fixture only"))[0]
        # Profile DB evidence: preserve a committed SQLite data row, validate after restore.
        person=wp.Personal(self.personal)
        proposal=person.propose("goals.testqa","synthetic approved goal","fixture-project","fixture-record")
        person.decide(proposal["id"],"approve")
        self.profile_db=self.personal/".personal-runtime/profile.sqlite3"
        (self.personal/"finance"/"fixture-note.md").write_text("synthetic finance fixture")
        (self.personal/"finance"/"fixture-note.md").chmod(0o600)
        self.env={**os.environ,"HOME":str(self.home),"USERPROFILE":str(self.home),"PATH":str(self.bin)+os.pathsep+os.environ.get("PATH",""),"PYTHONUTF8":"1"}
        fake_restic_script(self.bin/"restic",self.transport)
        (self.bin/"rclone").write_text("#!/bin/sh\ncase \"$1\" in listremotes) printf \"fixturedrive: drive\\n\";; version|--version) printf \"rclone fixture\\n\";; *) exit 88;; esac\n")
        (self.bin/"rclone").chmod(0o700)
        with patch.dict(os.environ,{"HOME":str(self.home),"USERPROFILE":str(self.home)}):
            self.config=doctor.settings_file()
            doctor.write_settings(self.config,{"version":1,"frameworks":{},"vaults":{str(self.knowledge):str(self.raw)},"personal":{str(self.knowledge):{"path":str(self.personal),"id":self.personal_id}},"rawstore_ids":{str(self.raw):self.raw_id}})
    def source(self,name,data):
        p=self.root/name;p.write_bytes(data);p.chmod(0o600);return p
    def calls(self):
        log=self.transport/"calls.jsonl"
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    def mode(self,**kw):
        (self.transport/"mode.json").write_text(json.dumps(kw))
    def command(self,*args, timeout=30, **kw):
        return subprocess.run([str(x) for x in args],cwd=self.root,env=self.env,capture_output=True,text=True,timeout=timeout,**kw)
    def no_live_changes(self):
        return {str(p):hashlib.sha256(p.read_bytes()).hexdigest() for r in (self.personal,self.knowledge,self.raw) for p in r.rglob("*") if p.is_file() and not p.is_symlink()}

import time


TOOL=TOOLS/"wiki_backup.py"

@unittest.skipUnless(os.name=="posix","personal backup supports private local POSIX filesystem")
class BackupAdversarial(Fixture):
    def cli(self,*args,**kwargs):
        return self.command(sys.executable,"-B",TOOL,"--vault",self.knowledge,*args,**kwargs)
    def good(self,result):
        self.assertEqual(result.returncode,0,(result.stdout,result.stderr))
        self.assertNotIn(SYNTHETIC_SECRET,result.stdout+result.stderr)
        return result
    def bad(self,result):
        self.assertNotEqual(result.returncode,0,(result.stdout,result.stderr))
        self.assertNotIn(SYNTHETIC_SECRET,result.stdout+result.stderr)
        return result
    def setup_backup(self,enable=True):
        self.good(self.cli("setup","--remote","fixturedrive","--password-file",self.password,*(["--enable"] if enable else [])))
    def init_backup(self):
        self.setup_backup()
        self.good(self.cli("init"))
    def select(self,*digests):
        for sha in digests: self.good(self.cli("select","--add",sha))
    def backup(self,*digests):
        self.init_backup();self.select(*digests)
        self.good(self.cli("backup"))
        return self.latest()
    def latest(self):
        snaps=self.transport/"snapshots"
        self.assertTrue(snaps.is_dir(),self.calls())
        data=list(snaps.iterdir());self.assertTrue(data,self.calls())
        return max(data,key=lambda p:p.stat().st_mtime_ns)
    def calls_after(self,idx,command=None):
        found=self.calls()[idx:]
        return [c for c in found if c["command"]==command] if command else found
    def restore(self,snap,dest):
        return self.cli("restore","--snapshot",snap.name,"--destination",dest)
    def assert_no_transport_after(self,idx):
        self.assertFalse([c for c in self.calls_after(idx) if c["command"] not in ("unknown",)],self.calls_after(idx))

    def test_scope_only_personal_and_explicit_original(self):
        before=self.no_live_changes()
        snap=self.backup(self.digest)
        after=self.no_live_changes()
        self.assertEqual(before,after,"backup modified live source files")
        tree=snap/"tree"
        contents={str(p.relative_to(tree)):p.read_bytes() for p in tree.rglob("*") if p.is_file()}
        self.assertTrue(contents)
        self.assertFalse(any(p.name in ("catalog.sqlite3","source.txt","password","paths.json","rclone.conf") for p in tree.rglob("*")))
        self.assertEqual(sum(p.name==self.digest and p.is_file() for p in tree.rglob("*")),1)
        self.assertFalse(any(p.name in (self.unselected,self.project_digest,self.knowledge_digest,self.foreign_digest,self.orphan) and p.is_file() for p in tree.rglob("*")))
        for value in contents.values():
            for foreign in (FOREIGN_CONTENT,PROJECT_CONTENT,KNOWLEDGE_CONTENT,SYNTHETIC_SECRET.encode()):
                self.assertNotIn(foreign,value)
        # Unselected *extracted* content is correctly part of PersonalVault, not a raw original selection.
        self.assertTrue(any(value==UNSELECTED_CONTENT and "part-" in path for path,value in contents.items()))
        self.assertTrue(any(value==PRIVATE_CONTENT and self.digest in path for path,value in contents.items()))
        self.assertFalse(any("prune" in c["argv"] or "forget" in c["argv"] for c in self.calls()))

    def test_unselected_raw_objects_not_uploaded_by_default(self):
        snap=self.backup()
        self.assertFalse(any(p.name==self.digest and p.is_file() for p in (snap/"tree").rglob("*")))
        self.assertFalse(any(p.name==self.unselected and p.is_file() for p in (snap/"tree").rglob("*")))
        self.assertTrue(any(p.name=="whoami.md" for p in (snap/"tree").rglob("*")))

    def test_nonpersonal_and_invalid_digest_never_select(self):
        self.init_backup()
        n=len(self.calls())
        for sha in (self.project_digest,self.knowledge_digest,self.foreign_digest,self.orphan,"f"*64,"../fixture","--repo=anything"):
            with self.subTest(sha=sha):self.bad(self.cli("select","--add",sha))
        self.assert_no_transport_after(n)
        self.select(self.digest)
        self.good(self.cli("backup"))
        tree=self.latest()/"tree"
        self.assertTrue(any(p.name==self.digest and p.is_file() for p in tree.rglob("*")))
        self.assertFalse(any(p.name in (self.project_digest,self.knowledge_digest,self.foreign_digest,self.orphan) and p.is_file() for p in tree.rglob("*")))

    def test_selected_original_bytes_corrupted_after_selection(self):
        self.init_backup();self.select(self.digest)
        fixture=self.store.object_path(self.digest);fixture.chmod(0o600);fixture.write_bytes(b"bad original")
        n=len(self.calls());self.bad(self.cli("backup"))
        self.assertFalse(self.calls_after(n,"backup"))

    def test_selected_original_missing_after_selection(self):
        self.init_backup();self.select(self.digest)
        self.store.object_path(self.digest).unlink()
        n=len(self.calls());self.bad(self.cli("backup"))
        self.assertFalse(self.calls_after(n,"backup"))

    def test_selected_extraction_manifest_tamper(self):
        self.init_backup();self.select(self.digest)
        (self.personal/"raw/imports"/self.digest/"manifest.json").write_text("{}")
        n=len(self.calls());self.bad(self.cli("backup"))
        self.assertFalse(self.calls_after(n,"backup"))

    def test_symlink_to_foreign_vault_or_file_never_uploaded(self):
        self.init_backup()
        # Both directory and file links intentionally point at out-of-scope synthetic data.
        (self.personal/"health"/"foreignlink").symlink_to(self.foreign,target_is_directory=True)
        (self.personal/"career"/"foreignfile").symlink_to(self.source_foreign)
        n=len(self.calls())
        self.bad(self.cli("backup"))
        self.assertFalse(self.calls_after(n,"backup"))

    def test_hardlinked_foreign_data_never_uploaded(self):
        self.init_backup()
        os.link(self.source_foreign,self.personal/"health"/"foreignlink")
        n=len(self.calls());self.bad(self.cli("backup"))
        self.assertFalse(self.calls_after(n,"backup"))

    def test_fifo_special_file_refused_without_hang(self):
        self.init_backup()
        os.mkfifo(self.personal/"health"/"pipe",0o600)
        n=len(self.calls());self.bad(self.cli("backup",timeout=10))
        self.assertFalse(self.calls_after(n,"backup"))

    def test_password_file_permissions(self):
        self.password.chmod(0o644)
        self.bad(self.cli("setup","--remote","fixturedrive","--password-file",self.password,"--enable"))
        self.assertFalse(any(c["command"] in ("backup","init") for c in self.calls()))

    def test_password_file_alias_and_inside_source(self):
        inside=self.personal/"secret-password";inside.write_text(SYNTHETIC_SECRET);inside.chmod(0o600)
        alias=self.root/"pwd-link";alias.symlink_to(self.password)
        for path in (inside,alias):
            with self.subTest(path=path):self.bad(self.cli("setup","--remote","fixturedrive","--password-file",path,"--enable"))
        self.assertFalse(any(c["command"] in ("backup","init") for c in self.calls()))

    def test_remote_argument_refuses_traversal_and_injection(self):
        for remote in ("--password-command=evil","../else","rclone:other:folder","file:/outside","fixturedrive/path","fixturedrive\nother"):
            with self.subTest(remote=remote):
                self.bad(self.cli("setup","--remote",remote,"--password-file",self.password,"--enable"))
        self.assertFalse(any(c["command"] in ("backup","init") for c in self.calls()))

    def test_no_activation_no_remote_writes(self):
        n=len(self.calls())
        self.bad(self.cli("backup"))
        self.assert_no_transport_after(n)
        self.bad(self.cli("setup","--remote","fixturedrive","--password-file",self.password))
        n=len(self.calls())
        self.bad(self.cli("backup"))
        self.assertFalse(self.calls_after(n,"backup"))

    def test_remote_failure_and_stderr_secret_no_false_success(self):
        self.init_backup();self.select(self.digest)
        self.mode(fail_command="backup",error=SYNTHETIC_SECRET+" fake backend failure")
        before=self.no_live_changes()
        self.bad(self.cli("backup"))
        self.assertEqual(before,self.no_live_changes())
        # No credential in status or messages after error.
        c=self.cli("status");self.assertNotIn(SYNTHETIC_SECRET,c.stdout+c.stderr)
        self.mode();self.good(self.cli("backup"))

    def test_partial_backup_and_malformed_summary_not_success(self):
        self.init_backup();self.select(self.digest)
        for mode in ({"partial":True},{"malformed_summary":True}):
            with self.subTest(mode=mode):
                self.mode(**mode);self.bad(self.cli("backup"))
        self.mode();self.good(self.cli("backup"))

    def test_restore_verified_into_new_empty_location(self):
        snap=self.backup(self.digest);before=self.no_live_changes()
        dest=self.root/"restore"
        self.good(self.restore(snap,dest))
        self.assertEqual(before,self.no_live_changes())
        self.assertTrue(dest.exists())
        profile=next(dest.rglob("profile.sqlite3"))
        with sqlite3.connect(f"{profile.as_uri()}?mode=ro",uri=True) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0],"ok")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM fact").fetchone()[0],1)
        originals=[p for p in dest.rglob("*") if p.is_file() and p.name==self.digest]
        self.assertEqual(len(originals),1);self.assertEqual(originals[0].read_bytes(),PRIVATE_CONTENT)

    def test_restore_refuses_existing_or_overlapping_destination(self):
        snap=self.backup(self.digest)
        existing=self.root/"existing";existing.mkdir(0o700);sentinel=existing/"sentinel";sentinel.write_text("do not change")
        for dest in (existing,self.personal,self.raw,self.knowledge,self.personal/"new-sub",self.raw/"new-sub",self.knowledge/"new-sub"):
            with self.subTest(dest=dest):
                before=self.no_live_changes();self.bad(self.restore(snap,dest));self.assertEqual(before,self.no_live_changes())
        self.assertEqual(sentinel.read_text(),"do not change")

    def test_restore_refuses_parent_symlink_or_existing_symlink(self):
        snap=self.backup(self.digest)
        out=self.root/"outside";out.mkdir(0o700)
        link=self.root/"restore-link";link.symlink_to(out,target_is_directory=True)
        for dest in (link,link/"new"):
            with self.subTest(dest=dest):self.bad(self.restore(snap,dest))
        self.assertEqual(list(out.iterdir()),[])

    def test_restore_detects_tamper_extra_files_and_links(self):
        snap=self.backup(self.digest);before=self.no_live_changes()
        for i,mode in enumerate(({"tamper":True},{"extra_file":True},{"link":True})):
            with self.subTest(mode=mode):
                dest=self.root/f"bad-restore-{i}";self.mode(**mode)
                self.bad(self.restore(snap,dest))
                self.assertEqual(before,self.no_live_changes())
                # Failure must not publish partially verified data at the user's final path.
                self.assertFalse(dest.exists())

    def test_restore_backend_failure_no_output_published(self):
        snap=self.backup(self.digest);before=self.no_live_changes()
        dest=self.root/"restore-failed";self.mode(fail_command="restore",error=SYNTHETIC_SECRET)
        self.bad(self.restore(snap,dest))
        self.assertFalse(dest.exists());self.assertEqual(before,self.no_live_changes())

    def test_restore_invalid_snapshot_refused(self):
        self.init_backup()
        for snapshot in ("../escape","latest","--target=/outside","f"*63):
            with self.subTest(snapshot=snapshot):
                dest=self.root/"unexpected";n=len(self.calls())
                self.bad(self.cli("restore","--snapshot",snapshot,"--destination",dest))
                self.assertFalse(dest.exists());self.assertFalse(self.calls_after(n,"restore"))

    def test_selected_duplicate_retry_and_remove(self):
        self.init_backup();self.select(self.digest,self.digest)
        self.good(self.cli("backup"))
        tree=self.latest()/"tree"
        self.assertEqual(sum(p.is_file() and p.name==self.digest for p in tree.rglob("*")),1)
        self.good(self.cli("select","--remove",self.digest))
        self.good(self.cli("backup"))
        self.assertFalse(any(p.is_file() and p.name==self.digest for p in (self.latest()/"tree").rglob("*")))

    def test_concurrent_backup_does_not_double_publish(self):
        self.init_backup();self.select(self.digest)
        self.mode(delay_command="backup",delay=2)
        cmd=[sys.executable,"-B",str(TOOL),"--vault",str(self.knowledge),"backup"]
        p=subprocess.Popen(cmd,cwd=self.root,env=self.env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            deadline=time.monotonic()+7
            while not any(c["command"]=="backup" for c in self.calls()) and p.poll() is None and time.monotonic()<deadline:time.sleep(.02)
            self.assertTrue(any(c["command"]=="backup" for c in self.calls()),"fixture did not start")
            self.bad(self.cli("backup"))
            out,err=p.communicate(timeout=15)
            self.assertEqual(p.returncode,0,(out,err))
            self.assertEqual(sum(c["command"]=="backup" for c in self.calls()),1)
        finally:
            if p.poll() is None:p.kill();p.wait()

    def test_restic_env_injections_not_forwarded(self):
        self.init_backup()
        self.env.update(RESTIC_PASSWORD=SYNTHETIC_SECRET,RESTIC_PASSWORD_COMMAND="fixture-not-a-command",RESTIC_REPOSITORY="fixture-foreign-repository")
        self.good(self.cli("backup"))
        calls=[c for c in self.calls() if c["command"]=="backup"]
        self.assertTrue(calls)
        for c in calls:
            self.assertFalse(c["password_env"])
            self.assertFalse(c["password_command_env"])
            self.assertFalse(c["repository_env"])
            self.assertNotIn(SYNTHETIC_SECRET,json.dumps(c["argv"]))

    def test_personal_marker_changed_after_configuration_refuses_backup(self):
        self.init_backup()
        marker=self.personal/"system/personal-vault.json"
        data=json.loads(marker.read_text());data["id"]="1"*32;marker.write_text(json.dumps(data))
        n=len(self.calls());self.bad(self.cli("backup"))
        self.assertFalse(self.calls_after(n,"backup"))

    def test_new_device_recovery_and_rebuild_only_selected(self):
        snap=self.backup(self.digest);before=self.no_live_changes()
        self.env["HOME"]=self.env["USERPROFILE"]=str(self.root/"new-device-home")
        Path(self.env["HOME"]).mkdir(0o700)
        dest=self.root/"new-device-restore"
        self.good(self.cli("restore-remote","--personal-id",self.personal_id,"--remote","fixturedrive","--password-file",self.password,"--snapshot",snap.name,"--destination",dest))
        new_raw=self.root/"rebuilt-raw"
        self.good(self.cli("rebuild-selected","--bundle",dest,"--new-rawstore",new_raw))
        from wiki_rawstore import RawStore
        rebuilt=RawStore(new_raw)
        self.assertTrue(rebuilt.verify(dest/"PersonalVault",self.digest)["verified"])
        with rebuilt.db() as db:
            rows=db.execute("SELECT hash,domain,vault_id,status FROM route").fetchall()
            self.assertEqual([tuple(r) for r in rows],[(self.digest,"personal",self.personal_id,"complete")])
        self.bad(self.cli("rebuild-selected","--bundle",dest,"--new-rawstore",new_raw))
        self.assertEqual(before,self.no_live_changes())

    def test_new_device_restore_wrong_identity_refused(self):
        snap=self.backup(self.digest);dest=self.root/"foreign-restore"
        self.bad(self.cli("restore-remote","--personal-id",self.foreign_id,"--remote","fixturedrive","--password-file",self.password,"--snapshot",snap.name,"--destination",dest))
        self.assertFalse(dest.exists())

    def test_restore_preflight_rejects_unsafe_nodes_before_write(self):
        snap=self.backup(self.digest)
        for i,mode in enumerate(({"unsafe_remote_path":True},{"unsafe_node":True})):
            with self.subTest(mode=mode):
                self.mode(**mode);idx=len(self.calls())
                dest=self.root/f"unsafe-{i}"
                self.bad(self.restore(snap,dest))
                self.assertFalse(self.calls_after(idx,"restore"))
                self.assertFalse(dest.exists())

    def test_unconfirmed_tag_never_restorable(self):
        self.init_backup();self.select(self.digest)
        self.mode(fail_command="tag")
        self.bad(self.cli("backup"));partial=self.latest()
        self.mode()
        result=self.good(self.cli("snapshots"))
        self.assertEqual(json.loads(result.stdout)["snapshots"],[])
        idx=len(self.calls());dest=self.root/"incomplete-restore"
        self.bad(self.restore(partial,dest))
        self.assertFalse(dest.exists());self.assertFalse(self.calls_after(idx,"restore"))

    def test_tick_retries_only_failed_slot_not_duplicate_success(self):
        self.init_backup()
        self.mode(fail_command="check")
        self.bad(self.cli("tick"))
        n=len(self.calls())
        self.mode()
        self.good(self.cli("tick"))
        self.assertTrue(self.calls_after(n,"check"))
        self.assertFalse(self.calls_after(n,"backup"))
        self.assertFalse(self.calls_after(n,"restore"))
        n=len(self.calls())
        self.good(self.cli("tick"))
        self.assert_no_transport_after(n)

    def test_disable_and_reenable_preserves_selection(self):
        self.init_backup();self.select(self.digest)
        self.good(self.cli("disable"))
        n=len(self.calls())
        self.bad(self.cli("tick"));self.bad(self.cli("backup"))
        self.assert_no_transport_after(n)
        self.setup_backup()
        self.good(self.cli("backup"))
        self.assertTrue(any(p.is_file() and p.name==self.digest for p in (self.latest()/"tree").rglob("*")))

    def test_non_drive_remote_refused(self):
        self.setup_backup()
        (self.bin/"rclone").write_text("#!/bin/sh\nprintf 'fixturedrive: s3\\n'\n")
        (self.bin/"rclone").chmod(0o700)
        self.bad(self.cli("init"))
        self.assertFalse([c for c in self.calls() if c["command"]=="init"])

    def test_interrupt_leaves_no_running_transport_or_plaintext_stage(self):
        self.init_backup();self.select(self.digest)
        self.mode(delay_command="backup",delay=8)
        cmd=[sys.executable,"-B",str(TOOL),"--vault",str(self.knowledge),"backup"]
        p=subprocess.Popen(cmd,cwd=self.root,env=self.env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            deadline=time.monotonic()+7
            while not any(c["command"]=="backup" for c in self.calls()) and p.poll() is None and time.monotonic()<deadline:time.sleep(.02)
            self.assertTrue(any(c["command"]=="backup" for c in self.calls()),"fixture did not start")
            p.terminate();out,err=p.communicate(timeout=10)
            self.assertNotEqual(p.returncode,0)
            self.assertFalse(list(self.config.parent.glob("personal-backup-*/stage-*")))
            self.assertFalse((self.transport/"snapshots").exists() and list((self.transport/"snapshots").iterdir()))
            child=next(c["pid"] for c in self.calls() if c["command"]=="backup")
            with self.assertRaises(ProcessLookupError): os.kill(child,0)
            status=self.good(self.cli("status"))
            self.assertEqual(json.loads(status.stdout)["state"]["jobs"]["backup"]["status"],"failed")
            self.assertNotIn(SYNTHETIC_SECRET,status.stdout)
        finally:
            if p.poll() is None:p.kill();p.wait()

    def test_old_restic_version_unavailable_refused(self):
        self.setup_backup()
        self.mode(old_version=True)
        self.bad(self.cli("init"))
        self.assertFalse(any(c["command"]=="init" for c in self.calls()))

@unittest.skipUnless(os.name=="posix","personal backup requires POSIX")
class BundleAdversarial(Fixture):
    def stage(self,selected=None):
        import wiki_backup as wb
        bundle=self.root/"bundle"
        manifest=wb.stage_bundle(wp.Personal(self.personal),self.store,[self.digest] if selected is None else selected,bundle)
        return wb,bundle,manifest
    def update_manifest(self,wb,bundle,manifest):
        (bundle/"manifest.json").write_bytes(wb.encode(manifest))
    def test_manifest_duplicate_json_key_refused(self):
        wb,bundle,manifest=self.stage()
        m=bundle/"manifest.json"
        m.write_text('{"schema_version":1,'+m.read_text()[1:])
        with self.assertRaises((ValueError,OSError)):wb.verify_bundle(bundle,self.personal_id)
    def test_manifest_wrong_id_and_duplicate_selected_refused(self):
        wb,bundle,manifest=self.stage()
        with self.assertRaises((ValueError,OSError)):wb.verify_bundle(bundle,self.foreign_id)
        manifest["selected"].append(manifest["selected"][0])
        self.update_manifest(wb,bundle,manifest)
        with self.assertRaises((ValueError,OSError)):wb.verify_bundle(bundle,self.personal_id)
    def test_manifest_unsafe_relative_filename_refused(self):
        wb,bundle,manifest=self.stage()
        manifest["files"]["../foreign.txt"]={"size":self.source_foreign.stat().st_size,"sha256":self.foreign_digest}
        self.update_manifest(wb,bundle,manifest)
        with self.assertRaises((ValueError,OSError)):wb.verify_bundle(bundle,self.personal_id)
    def test_restore_self_consistent_nested_foreign_marker_refused(self):
        wb,bundle,manifest=self.stage()
        src=bundle/"PersonalVault"/"work"/"disguised"/"system"
        src.mkdir(parents=True);(src/"vault-structure-version.txt").write_text("1.0.0\n")
        dirs,files,_=wb.scan_tree(bundle)
        manifest["dirs"]=dirs
        manifest["files"]={n:wb.file_info(bundle/n) for n in files if n!="manifest.json"}
        self.update_manifest(wb,bundle,manifest)
        with self.assertRaises((ValueError,OSError)):wb.verify_bundle(bundle,self.personal_id)
    def test_credential_and_runtime_files_excluded(self):
        for rel in ("finance/rclone.conf","health/password.txt","system/token.json","work/.env.local","work/private.key","system/secrets/data.txt",".personal-runtime/queue.json"):
            target=self.personal/rel
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_text(SYNTHETIC_SECRET)
        wb,bundle,manifest=self.stage([])
        self.assertGreaterEqual(manifest["excluded_count"],7)
        for p in bundle.rglob("*"):
            if p.is_file():self.assertNotIn(SYNTHETIC_SECRET.encode(),p.read_bytes())
    def test_case_collision_refused(self):
        first=self.personal/"work"/"Conflicted.md"; second=self.personal/"work"/"conflicted.md"
        first.write_text("a");second.write_text("b")
        if first.samefile(second):self.skipTest("case-insensitive fixture volume")
        with self.assertRaises((ValueError,OSError)):self.stage([])
    def test_sqlite_consistent_committed_snapshot_with_uncommitted_write(self):
        # SQLite profile source is a live DB. An uncommitted mutation must not enter backup.
        connection=sqlite3.connect(self.profile_db)
        try:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("INSERT INTO grant_scope VALUES (?,?)",("test-uncommitted","goals.testqa"))
            wb,bundle,manifest=self.stage([])
            dbfile=bundle/"PersonalVault"/".personal-runtime"/"profile.sqlite3"
            with sqlite3.connect(dbfile) as restored:
                self.assertEqual(restored.execute("PRAGMA integrity_check").fetchone()[0],"ok")
                self.assertEqual(restored.execute("SELECT COUNT(*) FROM grant_scope WHERE project='test-uncommitted'").fetchone()[0],0)
        finally:
            connection.rollback();connection.close()
    def test_source_changed_during_staging_refused(self):
        import wiki_backup as wb
        original=wb.copy_file
        target=self.personal/"finance"/"fixture-note.md"
        def copy_mutate(source,dest,*args,**kw):
            out=original(source,dest,*args,**kw)
            if source==target:target.write_text("synthetic mutation")
            return out
        with patch.object(wb,"copy_file",side_effect=copy_mutate):
            with self.assertRaises((ValueError,OSError)):self.stage([])
    def test_selected_original_duplicate_in_direct_stage_refused(self):
        with self.assertRaises((ValueError,OSError)):self.stage([self.digest,self.digest])
    def test_original_digest_and_size_tamper_refused(self):
        wb,bundle,manifest=self.stage()
        original=bundle/"originals"/self.digest
        original.write_bytes(b"wrong data")
        manifest["files"]["originals/"+self.digest]=wb.file_info(original)
        self.update_manifest(wb,bundle,manifest)
        with self.assertRaises((ValueError,OSError)):wb.verify_bundle(bundle,self.personal_id)

if __name__=="__main__":
    unittest.main(verbosity=2)
