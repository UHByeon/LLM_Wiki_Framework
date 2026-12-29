"""Opt-in, personal-only encrypted snapshots via restic + rclone Google Drive.

No rawstore or KnowledgeVault tree is ever passed to the transport. POSIX only.
All config, credentials, staging and operational evidence remain local.
"""
from __future__ import annotations
import argparse
import contextlib
import datetime as dt
import fcntl
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import plistlib
import re
import shutil
import signal
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
import unicodedata
from uuid import uuid4
from zoneinfo import ZoneInfo

from wiki_local import distinct, outside_git, regular, digest, private_db, directory
from wiki_personal import Personal, check_personal, FOLDERS
from wiki_rawstore import RawStore
from doctor import settings_file, read_settings

SHA = re.compile(r"[a-f0-9]{64}")
ID = re.compile(r"[a-f0-9]{32}")
REMOTE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
TAG = "wiki-personal-v1"
COMPLETE = "wiki-personal-complete"
MAX_FILES = 200_000
MAX_MANIFEST = 64*1024*1024
MAX_ORIGINALS = 1000
PROFILE = ".personal-runtime/profile.sqlite3"
ROOT_FILES = {".gitignore", "AGENTS.md", "README.md", "whoami.md"}
DENY_DIRS = {".git", ".rawstore", "llm_wiki_knowledge", "llm_wiki_project"}
EXCLUDED = {".obsidian", ".qmd", ".graphify", "graphify-out", ".wiki-runtime", "__pycache__", ".local",
            ".venv", "node_modules", "cache", "caches", "credentials", "secrets", ".ssh", ".gnupg"}
class BackupError(ValueError): pass
def require(ok, reason):
    if not ok: raise BackupError(reason)
def stamp(st):
    return (st.st_dev,st.st_ino,st.st_mode,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
def canonical(path, exists=True):
    p=Path(path).expanduser().absolute()
    require(".." not in p.parts,"unsafe-path")
    # macOS /var and /tmp are fixed OS aliases. Canonicalize only those system paths.
    if sys.platform=="darwin":
        for alias in (Path("/tmp"),Path("/var")):
            if p==alias or alias in p.parents:
                p=alias.resolve()/p.relative_to(alias); break
    require(not any(x.is_symlink() for x in (p,*p.parents)),"linked-path")
    if exists: require(p.exists(),"missing-path")
    return p
def safe_relative(name):
    require(isinstance(name,str) and 0<len(name)<=4096 and "\\" not in name and ":" not in name and
            not any(ord(c)<32 or ord(c)==127 for c in name),"invalid-relative-path")
    p=PurePosixPath(name)
    require(not p.is_absolute() and p.as_posix()==name and all(x not in (".","..","") for x in p.parts)
            and name!=".","invalid-relative-path")
    return p
def norm(name):
    return unicodedata.normalize("NFC",name).casefold()
def unique(pairs):
    result={}
    for k,v in pairs:
        require(k not in result,"duplicate-json-key"); result[k]=v
    return result
def encode(value):
    return (json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+"\n").encode()
def load(path,limit=MAX_MANIFEST):
    with regular(path) as f: data=f.read(limit+1)
    require(len(data)<=limit,"metadata-too-large")
    return json.loads(data,object_pairs_hook=unique,parse_constant=lambda _: (_ for _ in ()).throw(BackupError("invalid-json")))
def atomic(path,value):
    canonical(path,exists=False)
    if os.path.lexists(path):
        s=path.lstat(); require(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_uid==os.geteuid() and not s.st_mode&0o077,"unsafe-state-file")
    fd,tmp=tempfile.mkstemp(prefix=".backup-state-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f: f.write(encode(value)); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        Path(tmp).unlink(missing_ok=True)
def private_file(path):
    p=canonical(path); s=p.lstat()
    require(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_uid==os.geteuid() and not s.st_mode&0o077,"private-file-required")
    return p
def private_dir(path,create=False):
    path=canonical(path,exists=not create)
    if create: path.mkdir(mode=0o700,exist_ok=True)
    directory(path,private=True)
    return path
def safe_dest(path,roots):
    path=canonical(path,exists=False)
    require(not os.path.lexists(path),"destination-exists")
    parent=canonical(path.parent)
    s=parent.lstat()
    require(stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and not s.st_mode&0o022,"unsafe-destination-parent")
    outside_git(parent)
    require(not any((p/"system/personal-vault.json").exists() or (p/"system/vault-structure-version.txt").exists()
                    or (p/".rawstore/store.json").exists() for p in (parent,*parent.parents)),"destination-in-store")
    for root in roots: distinct(path,root)
    return path
def file_excluded(name):
    n=name.casefold()
    return (n in EXCLUDED or n in {".ds_store","rclone.conf","restic-password","password","password.txt",
             "token.json","credentials.json","id_rsa","id_ed25519","config.json.secret"} or
            n.startswith((".env","token-","credential-",".backup-state-")) or n.endswith((".pem",".key",".p12",".pfx",".kdbx",".sqlite-wal",".sqlite-shm",".sqlite-journal",".sqlite3-wal",".sqlite3-shm",".sqlite3-journal",".db-wal",".db-shm",".db-journal")))
def path_allowed(rel):
    p=safe_relative(rel)
    if p.as_posix()==PROFILE or p.as_posix() in ROOT_FILES or p.as_posix()==".personal-runtime": return True
    if any(norm(x) in {norm(n) for n in DENY_DIRS} or file_excluded(x) or x.startswith(".") for x in p.parts):
        return False
    return True
def scan_tree(root,personal=False):
    """Inventory tree without following any link, crossing mounts, or allowing case aliases."""
    root=canonical(root); dev=root.stat().st_dev
    dirs=[]; files={}; excluded=0
    def visit(base,relative=""):
        nonlocal excluded
        before=base.lstat()
        require(stat.S_ISDIR(before.st_mode) and before.st_dev==dev,"unexpected-filesystem")
        seen=set()
        for child in sorted(base.iterdir(),key=lambda p:p.name):
            name=child.name; rel=f"{relative}/{name}" if relative else name
            safe_relative(rel)
            key=norm(name); require(key not in seen,"case-collision"); seen.add(key)
            s=child.lstat()
            require(s.st_dev==dev and (stat.S_ISDIR(s.st_mode) or (stat.S_ISREG(s.st_mode) and s.st_nlink==1)),"link-special-or-mount")
            if personal:
                require(norm(name) not in {norm(n) for n in DENY_DIRS},"nested-nonpersonal-store")
                # A copied KnowledgeVault or RawStore marker must never enter backup.
                require(not (norm(rel).endswith("/system/vault-structure-version.txt") or norm(rel)=="system/vault-structure-version.txt" or
                        (norm(rel).endswith("/system/personal-vault.json") and rel!="system/personal-vault.json")),"nested-nonpersonal-store")
                if not path_allowed(rel):
                    excluded+=1; continue
            if stat.S_ISDIR(s.st_mode):
                dirs.append(rel); visit(child,rel)
            else:
                require(len(files)<MAX_FILES,"file-count-limit")
                files[rel]=stamp(s)
        # Runtime SQLite sidecar creation is harmless; other directory changes invalidate snapshot.
        require(relative==".personal-runtime" or stamp(base.lstat())==stamp(before),"directory-changed")
    visit(root)
    return sorted(dirs),files,excluded

def sqlite_snapshot(source,dest):
    private_db(source,create=False)
    # SQLite backup provides a consistent committed snapshot, including WAL content.
    deadline=time.monotonic()+120
    uri=source.as_uri()+"?mode=ro"
    with contextlib.closing(sqlite3.connect(uri,uri=True,timeout=10)) as src, contextlib.closing(sqlite3.connect(dest)) as dst:
        def progress(*_):
            require(time.monotonic()<deadline,"sqlite-backup-timeout")
        src.backup(dst,pages=256,progress=progress,sleep=.05)
        require(dst.execute("PRAGMA integrity_check").fetchall()==[("ok",)],"sqlite-integrity")
        require(not dst.execute("PRAGMA foreign_key_check").fetchall(),"sqlite-foreign-key")
    dest.chmod(0o600)
    private_db(source,create=False)
def copy_file(source,dest,expected=None):
    h=hashlib.sha256(); n=0
    with regular(source) as inp,dest.open("xb") as out:
        for block in iter(lambda:inp.read(1024*1024),b""):
            h.update(block); n+=len(block); out.write(block)
        out.flush(); os.fsync(out.fileno())
    dest.chmod(0o600)
    if expected: require(h.hexdigest()==expected,"original-digest")
    return {"sha256":h.hexdigest(),"size":n}
def file_info(path):
    return {"sha256":digest(path),"size":path.stat().st_size}
def is_database(path):
    with regular(path) as f: magic=f.read(16)
    return magic==b"SQLite format 3\x00"
def selected_route(personal,store,sha):
    require(isinstance(sha,str) and SHA.fullmatch(sha),"invalid-original-sha")
    require(store is not None,"rawstore-unavailable")
    with store.db() as db:
        row=db.execute("SELECT r.*,o.size FROM route r JOIN object o USING(hash) WHERE r.hash=?",(sha,)).fetchone()
        require(row is not None and row["domain"]=="personal" and row["project"]=="" and
                row["vault_id"]==personal.id and row["status"]=="complete" and
                row["relative"]=="raw/imports/"+sha,"not-owned-complete-personal-original")
        result={"sha256":sha,"size":row["size"],"text_hash":row["text_hash"],
                "manifest_sha256":hashlib.sha256(row["manifest"].encode()).hexdigest()}
    checked=store.verify(personal.root,sha,expected_id=personal.id)
    require(checked["verified"] and checked["manifest_sha256"]==result["manifest_sha256"],"original-route-mismatch")
    return result

def verify_route(vault,record):
    sha=record["sha256"]; require(SHA.fullmatch(sha),"invalid-original-sha")
    folder=vault/"raw/imports"/sha
    p=folder/"manifest.json"; m=load(p)
    require(digest(p)==record["manifest_sha256"] and m.get("schema_version")==1 and m.get("project") is None
            and m.get("batch_id")==sha and m.get("source")=={"locator":"rawstore:sha256:"+sha,"revision":sha}
            and m.get("normalized_text_sha256")==record["text_hash"],"invalid-selected-route")
    files=m.get("files"); order=m.get("part_order")
    require(isinstance(files,dict) and isinstance(order,list) and order==sorted(files) and bool(order)
            and all(re.fullmatch(r"part-[0-9]{4,9}\.md",n) for n in order),"invalid-route-parts")
    require({x.name for x in folder.iterdir()}==set(files)|{"manifest.json"},"route-file-set")
    whole=hashlib.sha256()
    for n in order:
        with regular(folder/n) as f: data=f.read(80001)
        require(len(data)<=80000 and hashlib.sha256(data).hexdigest()==files[n],"route-part-digest")
        whole.update(data)
    require(whole.hexdigest()==m.get("extracted_sha256"),"route-extraction-digest")
    with regular(p) as f: return f.read(MAX_MANIFEST+1).decode()
def stage_bundle(personal,store,selected,bundle):
    """Create a complete private bundle, never touching nonpersonal original files."""
    require(isinstance(selected,(list,tuple)) and len(selected)<=MAX_ORIGINALS and len(set(selected))==len(selected),"invalid-selection")
    personal.root=canonical(personal.root)
    require(check_personal(personal.root)[1]==personal.id,"personal-identity")
    bundle=canonical(bundle,exists=False)
    require(not os.path.lexists(bundle),"staging-exists")
    distinct(bundle,personal.root,*( [store.root] if store else []))
    records=[selected_route(personal,store,sha) for sha in sorted(selected)]
    dirs,files,excluded=scan_tree(personal.root,personal=True)
    require(set(FOLDERS)<=set(dirs) and ROOT_FILES<=set(files) and "system/personal-vault.json" in files,"personal-structure")
    bundle.mkdir(mode=0o700); vault=bundle/"PersonalVault"; vault.mkdir(mode=0o700)
    orig=bundle/"originals"; orig.mkdir(mode=0o700)
    for d in sorted(dirs,key=lambda p:(p.count("/"),p)): (vault/d).mkdir(mode=0o700)
    for name,old in files.items():
        src=personal.root/name; dst=vault/name
        require(stamp(src.lstat())==old or name==PROFILE,"source-changed")
        if is_database(src):
            require(name==PROFILE or src.suffix.lower() in (".sqlite",".sqlite3",".db"),"unrecognized-database")
            sqlite_snapshot(src,dst)
        else:
            require(name!=PROFILE,"invalid-profile-db")
            copy_file(src,dst)
            require(stamp(src.lstat())==old,"source-changed")
    after_dirs,after_files,_=scan_tree(personal.root,personal=True)
    require(dirs==after_dirs and set(files)==set(after_files),"personal-tree-changed")
    for name in files:
        if name!=PROFILE: require(files[name]==after_files[name],"source-changed")
    for record in records:
        sha=record["sha256"]
        verify_route(vault,record)
        info=copy_file(store.object_path(sha),orig/sha,sha)
        require(info["size"]==record["size"] and selected_route(personal,store,sha)==record,"original-route-changed")
    quality_dirs,quality_files,_=scan_tree(bundle)
    manifest={"schema_version":1,"scope":"personal-only","personal_id":personal.id,
              "rawstore_id":store.id if records else None,"selected":records,"excluded_count":excluded,
              "dirs":quality_dirs,"files":{n:file_info(bundle/n) for n in quality_files}}
    (bundle/"manifest.json").write_bytes(encode(manifest)); (bundle/"manifest.json").chmod(0o600)
    verify_bundle(bundle,personal.id)
    return manifest

def verify_bundle(bundle,expected_id):
    bundle=canonical(bundle); manifest=load(bundle/"manifest.json")
    require(isinstance(manifest,dict) and set(manifest)=={"schema_version","scope","personal_id","rawstore_id","selected","excluded_count","dirs","files"}
            and type(manifest["schema_version"]) is int and manifest["schema_version"]==1 and manifest["scope"]=="personal-only"
            and manifest["personal_id"]==expected_id and ID.fullmatch(expected_id),"invalid-backup-manifest")
    records=manifest["selected"]
    require(isinstance(records,list) and len(records)<=MAX_ORIGINALS and
            (isinstance(manifest["rawstore_id"],str) and ID.fullmatch(manifest["rawstore_id"]) if records else manifest["rawstore_id"] is None)
            and type(manifest["excluded_count"]) is int and manifest["excluded_count"]>=0,"invalid-backup-selection")
    seen=set()
    for record in records:
        require(isinstance(record,dict) and set(record)=={"sha256","size","text_hash","manifest_sha256"} and
                all(isinstance(record[k],str) and SHA.fullmatch(record[k]) for k in ("sha256","text_hash","manifest_sha256"))
                and type(record["size"]) is int and 0<=record["size"]<=2*1024**3 and record["sha256"] not in seen,"invalid-original-record")
        seen.add(record["sha256"])
    dirs,files,_=scan_tree(bundle)
    require(isinstance(manifest["dirs"],list) and dirs==manifest["dirs"] and isinstance(manifest["files"],dict)
            and set(files)==set(manifest["files"])|{"manifest.json"},"bundle-file-set")
    require(set(x.name for x in bundle.iterdir())=={"PersonalVault","originals","manifest.json"} and
            set(x.name for x in (bundle/"originals").iterdir())==seen,"bundle-scope")
    vault=bundle/"PersonalVault"
    require(check_personal(vault)[1]==expected_id,"restored-personal-identity")
    _,_,excluded=scan_tree(vault,personal=True)
    require(excluded==0,"bundle-excluded-files")
    for rel in dirs+list(manifest["files"]):
        if rel.startswith("PersonalVault/"): require(path_allowed(rel.removeprefix("PersonalVault/")),"bundle-forbidden-path")
        else: require(rel in ("PersonalVault","originals") or (rel.startswith("originals/") and rel.split("/")[1] in seen and rel.count("/")==1),"bundle-forbidden-path")
    for name,metadata in manifest["files"].items():
        safe_relative(name)
        require(isinstance(metadata,dict) and set(metadata)=={"sha256","size"} and type(metadata["size"]) is int and metadata["size"]>=0 and
                isinstance(metadata["sha256"],str) and SHA.fullmatch(metadata["sha256"]) and file_info(bundle/name)==metadata,"bundle-digest")
    for r in records:
        require(file_info(bundle/"originals"/r["sha256"])=={"sha256":r["sha256"],"size":r["size"]},"restored-original-digest")
        verify_route(vault,r)
    for name in manifest["files"]:
        p=bundle/name
        if name.startswith("PersonalVault/") and is_database(p):
            with contextlib.closing(sqlite3.connect(p.as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
                require(db.execute("PRAGMA integrity_check").fetchall()==[("ok",)] and not db.execute("PRAGMA foreign_key_check").fetchall(),"restored-sqlite-integrity")
    return manifest

def environment():
    # Pin behavior to the locally authenticated rclone profile and explicit password file.
    env={k:v for k,v in os.environ.items() if not k.startswith(("RESTIC_","RCLONE_")) and k not in
         {"HTTP_PROXY","HTTPS_PROXY","ALL_PROXY","http_proxy","https_proxy","all_proxy"}}
    env["LC_ALL"]="C"; return env
def transport_call(argv,*,cwd=None,timeout=120):
    try:
        p=subprocess.Popen(argv,cwd=cwd,env=environment(),stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
    except FileNotFoundError: raise BackupError("transport-unavailable") from None
    try:
        out,err=p.communicate(timeout=timeout)
    except BaseException as exc:
        try: os.killpg(p.pid,signal.SIGKILL)
        except ProcessLookupError: pass
        p.communicate()
        if isinstance(exc,subprocess.TimeoutExpired): raise BackupError("transport-timeout") from None
        raise
    if p.returncode:
        # Never surface transport error output: it can contain private filenames/credentials.
        low=err.lower()
        raise BackupError("cloud-quota" if any(x in low for x in (b"storagequotaexceeded",b"quota exceeded",b"insufficient storage",b"no space left")) else "transport-failed")
    require(len(out)<=MAX_MANIFEST,"transport-output-too-large")
    return out
def remote_name(remote):
    require(isinstance(remote,str) and REMOTE.fullmatch(remote),"invalid-drive-remote")
    return remote
def password_file(path,roots):
    p=private_file(path); outside_git(p.parent)
    for root in roots: distinct(p,root)
    with regular(p) as f: data=f.read(4097)
    require(0<len(data)<=4096 and bool(data.strip()) and b"\0" not in data,"invalid-password-file")
    return p
def connection(remote,password,personal_id,roots):
    remote_name(remote); require(isinstance(personal_id,str) and ID.fullmatch(personal_id),"invalid-personal-id")
    return {"remote":remote,"password_file":str(password_file(password,roots)),"personal_id":personal_id}

class Restic:
    """Adapter; no secrets on argv except path to private password file, no unencrypted upload."""
    def __init__(self,config,root):
        self.config=config; self.root=root
        self.repository="rclone:"+remote_name(config["remote"])+":LLM-Wiki-Personal/"+config["personal_id"]
        require(ID.fullmatch(config["personal_id"]),"invalid-personal-id")
        self.password=private_file(config["password_file"])
        self.checked=False
    def preflight(self):
        if self.checked: return
        require(shutil.which("restic") and shutil.which("rclone"),"transport-unavailable")
        version=transport_call(["restic","version"],timeout=30).decode("utf-8")
        match=re.match(r"restic (\d+)\.(\d+)\.(\d+)\b",version)
        require(match and tuple(map(int,match.groups()))>=(0,17,0),"restic-version-unsupported")
        # This command prints only remote aliases and types, not auth tokens.
        output=transport_call(["rclone","listremotes","--long"],timeout=30).decode("utf-8")
        require(any(line.split()==[self.config["remote"]+":","drive"] for line in output.splitlines()),"remote-is-not-google-drive")
        self.checked=True
    def call(self,*args,cwd=None,timeout=3600):
        self.preflight()
        private_file(self.password)
        private_dir(self.root/"cache",create=True)
        return transport_call(["restic","--repo",self.repository,"--password-file",str(self.password),
                               "--cache-dir",str(self.root/"cache"),*args],cwd=cwd,timeout=timeout)
    def init(self):
        self.call("init",timeout=180)
    def snapshots(self,tag=COMPLETE):
        rows=json.loads(self.call("snapshots","--json","--tag",tag),object_pairs_hook=unique)
        require(isinstance(rows,list) and len(rows)<=MAX_FILES,"invalid-remote-snapshots")
        out=[]
        for row in rows:
            require(isinstance(row,dict),"invalid-remote-snapshot")
            tags=row.get("tags",[]); paths=row.get("paths",[])
            if not isinstance(tags,list) or tag not in tags or TAG not in tags: continue
            require(isinstance(row.get("id"),str) and SHA.fullmatch(row["id"]) and row.get("hostname")=="wiki-personal"
                    and isinstance(paths,list) and len(paths)==1 and isinstance(paths[0],str),"invalid-remote-snapshot")
            p=PurePosixPath(paths[0])
            require(p.is_absolute() and p.as_posix()==paths[0] and ".." not in p.parts and p.name=="bundle","invalid-snapshot-path")
            require(isinstance(row.get("time"),str),"invalid-snapshot-time")
            moment=dt.datetime.fromisoformat(row["time"].replace("Z","+00:00"))
            require(moment.tzinfo is not None,"invalid-snapshot-time")
            out.append(row)
        require(len({r["id"] for r in out})==len(out),"duplicate-remote-snapshot")
        return sorted(out,key=lambda r:dt.datetime.fromisoformat(r["time"].replace("Z","+00:00")),reverse=True)
    def backup(self,bundle):
        attempt="attempt-"+uuid4().hex
        output=self.call("backup","--json","--host","wiki-personal","--tag",TAG,"--tag",attempt,"--","bundle",cwd=bundle.parent)
        rows=[json.loads(line,object_pairs_hook=unique) for line in output.splitlines() if line.strip()]
        summaries=[row for row in rows if isinstance(row,dict) and row.get("message_type")=="summary"]
        require(len(summaries)==1 and isinstance(summaries[0].get("snapshot_id"),str) and
                SHA.fullmatch(summaries[0]["snapshot_id"]),"missing-successful-snapshot")
        snap=summaries[0]["snapshot_id"]
        # Restic may create an incomplete snapshot on exit 3; never mark it complete.
        # Tagging changes the snapshot ID. Resolve the unique attempt after tagging.
        self.call("tag","--add",COMPLETE,snap)
        complete=[r for r in self.snapshots(attempt) if COMPLETE in r["tags"]]
        require(len(complete)==1,"completion-tag-not-verified")
        return complete[0]["id"]
    def check(self):
        # Metadata plus actual sampled encrypted pack reads; monthly drill restores everything in newest completed snapshot.
        self.call("check","--read-data-subset=5%")
    def restore(self,snapshot,target):
        require(isinstance(snapshot,str) and SHA.fullmatch(snapshot),"full-snapshot-id-required")
        candidates=[r for r in self.snapshots() if r["id"]==snapshot]
        require(len(candidates)==1,"snapshot-not-complete-or-unknown")
        # Relative backup source bundle has logical tree /bundle even though metadata is absolute.
        base="/bundle"
        # Preflight tree before asking trusted restic to write any files.
        nodes=self.call("ls","--json",snapshot)
        found_manifest=False; seen=set()
        for line in nodes.splitlines():
            row=json.loads(line,object_pairs_hook=unique)
            if row.get("struct_type")=="snapshot": continue
            require(row.get("struct_type") in ("node",None) and row.get("type") in ("file","dir"),"unsafe-remote-node")
            path=row.get("path")
            require(isinstance(path,str) and path.startswith("/") and PurePosixPath(path).as_posix()==path and
                    ".." not in PurePosixPath(path).parts,"unsafe-remote-path")
            if path==base or base.startswith(path.rstrip("/")+"/"):
                require(row["type"]=="dir","unsafe-remote-ancestor"); continue
            require(path.startswith(base+"/"),"remote-outside-bundle")
            rel=path[len(base)+1:]; safe_relative(rel)
            require(norm(rel) not in seen,"remote-case-collision"); seen.add(norm(rel))
            require(len(seen)<=MAX_FILES+MAX_FILES,"remote-entry-limit")
            if rel=="manifest.json": found_manifest=True
            else:
                require(rel in ("PersonalVault","originals") or
                        (rel.startswith("PersonalVault/") and path_allowed(rel.removeprefix("PersonalVault/"))) or
                        (rel.startswith("originals/") and SHA.fullmatch(rel.removeprefix("originals/")) and row["type"]=="file"),"remote-outside-scope")
        require(found_manifest,"remote-manifest-missing")
        self.call("restore",snapshot+":"+base,"--target",str(target))
        return target

def registered(vault):
    vault=canonical(vault); settings=private_file(settings_file())
    data=read_settings(settings)
    item=data.get("personal",{}).get(str(vault)); raw=data.get("vaults",{}).get(str(vault))
    require(item is not None and raw is not None,"personal-not-registered")
    personal=Personal(canonical(item["path"]),expected_id=item["id"])
    raw=canonical(raw,exists=False)
    distinct(vault,raw,personal.root,settings.parent)
    outside_git(settings.parent)
    return personal,raw,data.get("rawstore_ids",{}).get(str(raw)),vault,settings.parent

def state_root(parent,personal_id,create=False):
    require(ID.fullmatch(personal_id),"invalid-personal-id")
    parent=canonical(parent); outside_git(parent)
    return private_dir(parent/("personal-backup-"+personal_id),create=create)

@contextlib.contextmanager
def locked(root):
    path=root/"lock"
    fd=os.open(path,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    try:
        s=os.fstat(fd); require(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_uid==os.geteuid() and not s.st_mode&0o077,"unsafe-lock")
        try: fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: raise BackupError("backup-busy") from None
        yield
    finally: os.close(fd)
def config_read(root,personal_id,roots,verify_password=True):
    config=load(private_file(root/"config.json"))
    require(isinstance(config,dict) and set(config)=={"schema_version","enabled","remote","password_file","personal_id","selected"} and
            type(config["schema_version"]) is int and config["schema_version"]==1 and config["personal_id"]==personal_id and
            type(config["enabled"]) is bool and isinstance(config["selected"],list) and len(config["selected"])<=MAX_ORIGINALS and
            all(isinstance(s,str) and SHA.fullmatch(s) for s in config["selected"]) and len(set(config["selected"]))==len(config["selected"]),"invalid-local-config")
    remote_name(config["remote"])
    require(isinstance(config["password_file"],str) and Path(config["password_file"]).is_absolute(),"invalid-password-path")
    if verify_password: password_file(config["password_file"],roots)
    return config
def state_read(root):
    p=root/"state.json"
    if not os.path.lexists(p): return {"schema_version":1,"jobs":{},"alert":None}
    state=load(private_file(p),1024*1024)
    require(isinstance(state,dict) and set(state)=={"schema_version","jobs","alert"} and state["schema_version"]==1 and
            isinstance(state["jobs"],dict) and set(state["jobs"])<={"backup","check","restore-test"},"invalid-local-state")
    for row in state["jobs"].values():
        require(isinstance(row,dict) and set(row)<={"status","attempt_at","completed_slot","last_success_at","snapshot_id","reason"} and
                row.get("status") in ("success","failed","running") and isinstance(row.get("attempt_at"),str),"invalid-local-state")
    return state
def now():
    return dt.datetime.now(ZoneInfo("Asia/Seoul"))
def slot(action,moment):
    if action=="backup": return moment.strftime("%Y-%m-%d")
    if action=="check":
        y,w,_=moment.isocalendar(); return f"{y}-W{w:02}"
    return moment.strftime("%Y-%m")
def getstore(raw,ident):
    require(isinstance(ident,str) and ID.fullmatch(ident),"rawstore-not-bound")
    return RawStore(canonical(raw),ident)
def run_job(action,config,root,personal,raw,raw_id,adapter,clock=None):
    moment=clock or now(); state=state_read(root); old=state["jobs"].get(action,{})
    state["jobs"][action]={**old,"status":"running","attempt_at":moment.isoformat(),"reason":None}
    atomic(root/"state.json",state)
    try:
        result={}
        if action=="backup":
            store=getstore(raw,raw_id) if config["selected"] else None
            with tempfile.TemporaryDirectory(prefix="stage-",dir=root) as tmp:
                bundle=Path(tmp)/"bundle"
                manifest=stage_bundle(personal,store,config["selected"],bundle)
                result={"snapshot_id":adapter.backup(bundle),"selected_count":len(manifest["selected"]),"excluded_count":manifest["excluded_count"]}
        elif action=="check": adapter.check()
        elif action=="restore-test":
            snapshots=adapter.snapshots(); require(bool(snapshots),"no-completed-snapshot")
            with tempfile.TemporaryDirectory(prefix="drill-",dir=root) as tmp:
                target=Path(tmp)/"bundle"; target.mkdir(mode=0o700)
                adapter.restore(snapshots[0]["id"],target)
                verify_bundle(target,personal.id)
                result={"snapshot_id":snapshots[0]["id"]}
        else: raise BackupError("invalid-job")
        new={**state["jobs"][action],"status":"success","completed_slot":slot(action,moment),"last_success_at":now().isoformat(),"reason":None}
        if "snapshot_id" in result: new["snapshot_id"]=result["snapshot_id"]
        state["jobs"][action]=new
        # Preserve unresolved alerts for other jobs; recompute from current statuses.
        state["alert"]=alert_summary(state)
        atomic(root/"state.json",state)
        return {"status":"success","job":action,**result}
    except BaseException as exc:
        reason=exc.args[0] if isinstance(exc,BackupError) and isinstance(exc.args[0],str) and re.fullmatch(r"[a-z0-9-]{1,80}",exc.args[0]) else "operation-failed"
        state["jobs"][action].update(status="failed",reason=reason)
        state["alert"]=alert_summary(state)
        atomic(root/"state.json",state)
        raise
def alert_summary(state):
    failed=sorted(k for k,v in state["jobs"].items() if v.get("status") in ("failed","running"))
    return {"jobs":failed,"status":"attention-required"} if failed else None
def due_jobs(state,moment):
    return [a for a in ("backup","check","restore-test") if state["jobs"].get(a,{}).get("completed_slot")!=slot(a,moment)]
def restore_to(adapter,snapshot,destination,expected_id,roots):
    dest=safe_dest(destination,roots)
    # A never-used private directory; no merge or overwrite. Failed restore remains in temporary staging only.
    with tempfile.TemporaryDirectory(prefix=".personal-restore-",dir=dest.parent) as tmp:
        target=Path(tmp)/"bundle"; target.mkdir(mode=0o700)
        adapter.restore(snapshot,target)
        verify_bundle(target,expected_id)
        # mkdir is atomic no-clobber reservation; copy to destination only after verification.
        # Build first and publish using a new directory reservation; no writes into existing paths.
        dest.mkdir(mode=0o700)
        try:
            dirs,files,_=scan_tree(target)
            for rel in sorted(dirs,key=lambda p:(p.count("/"),p)):
                (dest/rel).mkdir(mode=0o700)
            for rel in files: copy_file(target/rel,dest/rel)
            verify_bundle(dest,expected_id)
        except BaseException:
            # Never delete an operator-created directory or live data; leave isolated incomplete restore for review.
            raise BackupError("restore-incomplete-new-directory") from None
    return {"status":"restored-isolated","snapshot_id":snapshot}
def rebuild_selected(bundle,new_rawstore):
    """Rebuild selected personal originals into a NEW, independent RawStore only."""
    from wiki_rawstore import initialize
    bundle=canonical(bundle); personal=Personal(bundle/"PersonalVault")
    manifest=verify_bundle(bundle,personal.id)
    raw=safe_dest(new_rawstore,[bundle])
    require(manifest["selected"],"no-selected-originals")
    raw.mkdir(mode=0o700)
    ident=initialize(raw); store=RawStore(raw,ident)
    for r in manifest["selected"]:
        sha=r["sha256"]
        recovered, _=store.preserve(bundle/"originals"/sha,locator="personal-backup:sha256:"+sha)
        require(recovered==sha,"recovered-original-digest")
        text=verify_route(personal.root,r)
        with store.db() as db:
            db.execute("INSERT INTO route VALUES (?,?,?,?,?,?,?,?)",
                       (sha,r["text_hash"],personal.id,"personal","","raw/imports/"+sha,text,"complete"))
        store.verify(personal.root,sha,expected_id=personal.id)
    return {"status":"selected-originals-rebuilt","count":len(manifest["selected"]),"limited_scope":True}

def schedule_install(root,vault,personal_id):
    require(sys.platform=="darwin","macos-schedule-only")
    # Same local user, opt-in only; no global system service or cloud permissions.
    label="org.llm-wiki.personal-backup."+personal_id
    agents=canonical(Path.home()/"Library/LaunchAgents",exists=False)
    agents.mkdir(mode=0o700,exist_ok=True)
    require(agents.stat().st_uid==os.geteuid() and not agents.stat().st_mode&0o022,"unsafe-launchagents")
    dest=agents/(label+".plist")
    config=plistlib.dumps({"Label":label,"ProgramArguments":[sys.executable,str(Path(__file__).resolve()),"--vault",str(vault),"tick"],
                          "StartInterval":3600,"RunAtLoad":True,"StandardOutPath":str(root/"schedule.stdout.log"),
                          "StandardErrorPath":str(root/"schedule.stderr.log"),"EnvironmentVariables":{"PATH":"/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"}})
    for log in ("schedule.stdout.log","schedule.stderr.log"):
        p=root/log
        if not p.exists() and not p.is_symlink():
            fd=os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600); os.close(fd)
        private_file(p)
    if os.path.lexists(dest):
        with regular(private_file(dest)) as f: require(f.read()==config,"custom-schedule-preserved")
    else:
        fd=os.open(dest,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"wb") as f: f.write(config); f.flush(); os.fsync(f.fileno())
    domain=f"gui/{os.getuid()}"
    query=subprocess.run(["/bin/launchctl","print",domain+"/"+label],capture_output=True,timeout=30)
    if query.returncode:
        transport_call(["/bin/launchctl","bootstrap",domain,str(dest)],timeout=30)
        transport_call(["/bin/launchctl","print",domain+"/"+label],timeout=30)
    return {"status":"schedule-registered","label":label,"execution":"verify-first-tick"}

def notify_failure():
    if sys.platform!="darwin": return False
    try:
        p=subprocess.run(["/usr/bin/osascript","-e",
                          'display notification "PersonalVault 백업 점검이 필요합니다. 로컬 status를 확인하세요." with title "LLM Wiki Backup"'],
                         stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
        return p.returncode==0
    except (OSError,subprocess.SubprocessError): return False

ACTION=None
def main():
    global ACTION
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vault",type=Path,default=Path.cwd())
    subs=parser.add_subparsers(dest="action",required=True)
    setup=subs.add_parser("setup"); setup.add_argument("--remote",required=True); setup.add_argument("--password-file",required=True,type=Path); setup.add_argument("--enable",action="store_true")
    for action in ("init","status","selection","backup","check","restore-test","snapshots","tick","schedule-install","disable"): subs.add_parser(action)
    sel=subs.add_parser("select"); selgroup=sel.add_mutually_exclusive_group(required=True); selgroup.add_argument("--add"); selgroup.add_argument("--remove")
    r=subs.add_parser("restore"); r.add_argument("--snapshot",required=True); r.add_argument("--destination",required=True,type=Path)
    rr=subs.add_parser("restore-remote"); rr.add_argument("--personal-id",required=True); rr.add_argument("--remote",required=True); rr.add_argument("--password-file",required=True,type=Path); rr.add_argument("--snapshot",required=True); rr.add_argument("--destination",required=True,type=Path)
    rl=subs.add_parser("remote-snapshots"); rl.add_argument("--personal-id",required=True); rl.add_argument("--remote",required=True); rl.add_argument("--password-file",required=True,type=Path)
    rb=subs.add_parser("rebuild-selected"); rb.add_argument("--bundle",required=True,type=Path); rb.add_argument("--new-rawstore",required=True,type=Path)
    args=parser.parse_args(); action=args.action; ACTION=action
    if action=="rebuild-selected":
        result=rebuild_selected(args.bundle,args.new_rawstore)
    elif action in ("restore-remote","remote-snapshots"):
        # New-device recovery does not need an already registered PersonalVault.
        # Reject all configured active stores and never create a new identity automatically.
        parent=canonical(settings_file().parent,exists=False)
        parent.mkdir(mode=0o700,parents=True,exist_ok=True); private_dir(parent)
        outside_git(parent)
        settings=settings_file(); roots=[parent]
        if settings.exists() or settings.is_symlink():
            data=read_settings(private_file(settings))
            roots += [Path(x) for x in data["vaults"]] + [Path(x) for x in data["vaults"].values()] + [Path(x["path"]) for x in data.get("personal",{}).values()]
        conf=connection(args.remote,args.password_file,args.personal_id,roots[1:])
        root=state_root(parent,args.personal_id,create=True)
        require(not Path(conf["password_file"]).is_relative_to(root),"password-in-backup-state")
        # restore target cannot overlap any existing configured store or backup config.
        with locked(root):
            adapter=Restic(conf,root)
            if action=="remote-snapshots": result={"status":"listed","snapshots":[{"id":r["id"],"time":r["time"]} for r in adapter.snapshots()]}
            else: result=restore_to(adapter,args.snapshot,args.destination,args.personal_id,roots)
    else:
        personal,raw,raw_id,vault,parent=registered(args.vault)
        roots=[personal.root,raw,vault,parent]
        p=parent/("personal-backup-"+personal.id)
        if action=="status" and not p.exists() and not p.is_symlink():
            print(json.dumps({"status":"not-configured","enabled":False,"personal_id":personal.id})); return 0
        if action=="setup": require(args.enable,"explicit-enable-required")
        root=state_root(parent,personal.id,create=action=="setup")
        with locked(root):
            if action=="setup":
                require(args.enable,"explicit-enable-required")
                base=connection(args.remote,args.password_file,personal.id,roots[:3])
                require(not Path(base["password_file"]).is_relative_to(root),"password-in-backup-state")
                config={"schema_version":1,"enabled":True,**base,"selected":[]}
                if os.path.lexists(root/"config.json"):
                    old=config_read(root,personal.id,roots[:3])
                    require({k:old[k] for k in base}==base,"existing-config-preserved")
                    config={**old,"enabled":True}
                atomic(root/"config.json",config)
                result={"status":"configured","enabled":True,"personal_id":personal.id,"cloud_verified":False,"selected_count":len(config["selected"])}
            else:
                if action=="status" and not os.path.lexists(root/"config.json"):
                    print(json.dumps({"status":"not-configured","enabled":False,"personal_id":personal.id})); return 0
                config=config_read(root,personal.id,roots[:3],verify_password=action not in ("status","disable","selection"))
                require(not Path(config["password_file"]).is_relative_to(root),"password-in-backup-state")
                if action=="status":
                    try: password_file(config["password_file"],roots[:3]); credentials=True
                    except (OSError,ValueError,TypeError): credentials=False
                    result={"status":"configured","enabled":config["enabled"],"personal_id":personal.id,
                            "selected_count":len(config["selected"]),"state":state_read(root),"alert":alert_summary(state_read(root)),
                            "credentials_available":credentials,
                            "stale_private_staging":sum(x.name.startswith(("stage-","drill-")) for x in root.iterdir())}
                elif action=="selection":
                    result={"status":"listed-local-selection","selected":config["selected"]}
                elif action=="disable":
                    config["enabled"]=False; atomic(root/"config.json",config); result={"status":"disabled","enabled":False}
                else:
                    require(config["enabled"],"backup-disabled")
                    if action=="select":
                        sha=args.add or args.remove; require(SHA.fullmatch(sha),"invalid-original-sha")
                        selected=set(config["selected"])
                        if args.add:
                            selected_route(personal,getstore(raw,raw_id),sha)
                            require(len(selected)<MAX_ORIGINALS or sha in selected,"selection-limit")
                            selected.add(sha)
                        else: selected.discard(sha)
                        config["selected"]=sorted(selected); atomic(root/"config.json",config)
                        result={"status":"selection-updated","selected_count":len(selected),
                                "historical_snapshots_unchanged":True}
                    else:
                        adapter=Restic(config,root)
                        if action=="init": adapter.init(); result={"status":"initialized"}
                        elif action=="snapshots": result={"status":"listed","snapshots":[{"id":r["id"],"time":r["time"]} for r in adapter.snapshots()]}
                        elif action in ("backup","check","restore-test"):
                            result=run_job(action,config,root,personal,raw,raw_id,adapter)
                        elif action=="restore": result=restore_to(adapter,args.snapshot,args.destination,personal.id,roots)
                        elif action=="schedule-install": result=schedule_install(root,vault,personal.id)
                        elif action=="tick":
                            jobs=due_jobs(state_read(root),now()); results=[]
                            for job in jobs:
                                try: results.append(run_job(job,config,root,personal,raw,raw_id,adapter))
                                except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,subprocess.SubprocessError,RuntimeError):
                                    results.append({"status":"failed","job":job})
                            result={"status":"partial" if any(x["status"]=="failed" for x in results) else "success",
                                    "jobs":results,"alert":alert_summary(state_read(root))}
                            if result["status"]=="partial": result["notification_requested"]=notify_failure()
                        else: raise BackupError("unsupported-action")
    print(json.dumps(result,ensure_ascii=False))
    return 1 if result.get("status")=="partial" else 0

def interrupted(signum,frame):
    raise KeyboardInterrupt("interrupted")
if __name__=="__main__":
    signal.signal(signal.SIGTERM,interrupted)
    try: raise SystemExit(main())
    except KeyboardInterrupt: print('{"status":"failed","reason":"interrupted"}',file=sys.stderr); raise SystemExit(130)
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,subprocess.SubprocessError,RuntimeError) as e:
        reason=e.args[0] if isinstance(e,BackupError) and e.args and isinstance(e.args[0],str) and re.fullmatch(r"[a-z0-9-]{1,80}",e.args[0]) else "operation-failed"
        if ACTION=="tick": notify_failure()
        print(json.dumps({"status":"failed","reason":reason}),file=sys.stderr); raise SystemExit(1)
