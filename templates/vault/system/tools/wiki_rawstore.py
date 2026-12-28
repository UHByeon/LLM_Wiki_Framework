"""Central content-addressed originals, one canonical derived RAW route, local operator CLI."""
from __future__ import annotations
import argparse
from contextlib import closing, contextmanager
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import stat
import sys
import tempfile
import unicodedata

from wiki_local import (directory, digest, distinct, json_bytes, marker, outside_git, private_db,
                        publish, read_json, regular, root_path, subdir, sync_dir, parent_fd, same_parent)
from wiki_pdf import extract_pdf, MAX_TEXT_BYTES
from wiki_personal import check_personal, validate_project

LIMIT = 2*1024**3
CHARS_PER_PART = 20000
MARKER = ".rawstore/store.json"
SHA = re.compile(r"[0-9a-f]{64}")
SCHEMA = """
CREATE TABLE IF NOT EXISTS object (hash TEXT PRIMARY KEY, size INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS alias (hash TEXT, name TEXT, locator TEXT, PRIMARY KEY(hash,name,locator));
CREATE TABLE IF NOT EXISTS route (
 hash TEXT PRIMARY KEY, text_hash TEXT UNIQUE NOT NULL, vault_id TEXT NOT NULL,
 domain TEXT NOT NULL, project TEXT NOT NULL, relative TEXT NOT NULL, manifest TEXT NOT NULL,
 status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS equivalent (hash TEXT PRIMARY KEY, canonical TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS store_identity (id TEXT PRIMARY KEY);
"""

class TextHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden=0; self.out=[]
    def handle_starttag(self, tag, attrs):
        if tag in ("script","style","template"): self.hidden+=1
        if not self.hidden and tag in ("p","br","li","div","h1","h2","h3","tr"): self.out.append("\n")
    def handle_endtag(self, tag):
        if tag in ("script","style","template"): self.hidden=max(0,self.hidden-1)
        if not self.hidden and tag in ("p","div","li","tr"): self.out.append("\n")
    def handle_data(self,data):
        if not self.hidden: self.out.append(data)

def extract(path, suffix, ocr=False, language="kor+eng"):
    with regular(path) as f:
        magic=f.read(8)
    if suffix==".pdf" or magic.startswith(b"%PDF-"):
        return extract_pdf(path,ocr=ocr,language=language)
    if suffix not in {".md",".txt",".html",".htm"}:
        raise ValueError("지원 형식은 MD/TXT/HTML/PDF입니다.")
    with regular(path) as f:
        data=f.read(MAX_TEXT_BYTES+1)
    if len(data)>MAX_TEXT_BYTES:
        raise ValueError("텍스트 추출 한도 초과")
    text=data.decode("utf-8-sig")
    if "\x00" in text:
        raise ValueError("텍스트가 아닌 입력입니다.")
    if suffix in (".html",".htm"):
        parser=TextHTML(); parser.feed(text); parser.close(); text="".join(parser.out)
    return text.replace("\r\n","\n").replace("\r","\n"), {"extractor":"utf8-text-v1","status":"all-text"}

def validate_store(root):
    root=root_path(root)
    outside_git(root)
    if any((p/"system/vault-structure-version.txt").exists() or (p/"system/personal-vault.json").exists()
           for p in (root,*root.parents)):
        raise ValueError("Vault 안에서는 RawStore를 열 수 없습니다.")
    return root

def initialize(root):
    root=validate_store(root)
    private=subdir(root,".rawstore",create=True)
    directory(private,private=True)
    if (root/MARKER).exists() or (root/MARKER).is_symlink():
        return RawStore(root).id
    objects=subdir(private,"objects","sha256",create=True)
    if any(objects.iterdir()) or (private/"catalog.sqlite3").exists():
        raise ValueError("식별자 없는 기존 저장소는 자동 초기화하지 않습니다.")
    ident=marker(root/MARKER,"rawstore",initialize=True)
    with closing(sqlite3.connect(private_db(private/"catalog.sqlite3"))) as db, db:
        db.executescript(SCHEMA)
        db.execute("INSERT INTO store_identity VALUES (?)",(ident,))
    subdir(root,"inbox",create=True)
    return ident

def knowledge_id(vault, create=False):
    vault=root_path(vault)
    subdir(vault,"system")
    with regular(vault/"system/vault-structure-version.txt") as f:
        if f.read(32).strip()!=b"1.0.0": raise ValueError("KnowledgeVault 구조 불일치")
    return marker(vault/"system/rawstore-vault.json","knowledge-vault",initialize=create)

def split_text(text):
    if not text.strip():
        raise ValueError("추출한 텍스트가 없습니다.")
    if len(text.encode())>MAX_TEXT_BYTES:
        raise ValueError("추출 한도 초과")
    out=[]; start=0
    while start<len(text):
        cut=min(len(text),start+CHARS_PER_PART)
        if cut<len(text):
            newline=text.rfind("\n",start+CHARS_PER_PART//2,cut)
            if newline>=0: cut=newline+1
        out.append(text[start:cut].encode())
        start=cut
    return out

class RawStore:
    def __init__(self, root, expected_id=None):
        self.root=validate_store(root)
        self.private=subdir(self.root,".rawstore")
        directory(self.private,private=True)
        self.id=marker(self.root/MARKER,"rawstore")
        if expected_id is not None and self.id!=expected_id:
            raise ValueError("등록한 외장 RawStore 식별자가 다릅니다.")
        self.path=self.private/"catalog.sqlite3"
        if not self.path.is_file() or self.path.is_symlink(): raise ValueError("카탈로그가 없습니다. 백업 복구가 필요합니다.")
        self.objects=subdir(self.private,"objects","sha256")
        directory(self.objects,private=True); directory(self.objects.parent,private=True)
        with self.db(): pass
    @contextmanager
    def db(self):
        if not self.path.is_file() or self.path.is_symlink(): raise ValueError("카탈로그 유실; 백업 복구 필요")
        dbpath=private_db(self.path,create=False)
        with closing(sqlite3.connect(f"{dbpath.as_uri()}?mode=rw",uri=True,timeout=60)) as db, db:
            db.row_factory=sqlite3.Row
            tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {"object","alias","route","equivalent","store_identity"}<=tables: raise ValueError("카탈로그 구조 손상")
            if [r[0] for r in db.execute("SELECT id FROM store_identity")]!=[self.id]: raise ValueError("카탈로그 식별자 불일치")
            db.execute("BEGIN IMMEDIATE")
            yield db
    def object_path(self, sha, create=False):
        if not isinstance(sha,str) or not SHA.fullmatch(sha): raise ValueError("SHA-256 형식 오류")
        folder=subdir(self.objects,sha[:2],create=create)
        directory(folder,private=True)
        return folder/sha
    def preserve(self, source, locator=None):
        source=Path(source).expanduser().absolute()
        if source.is_relative_to(self.private): raise ValueError("객체 저장소 파일을 다시 접수하지 않습니다.")
        fd,name=tempfile.mkstemp(prefix=".object-",dir=self.private)
        temp=Path(name)
        try:
            h=hashlib.sha256(); size=0
            with os.fdopen(fd,"wb") as out, regular(source) as original:
                for block in iter(lambda:original.read(1024*1024),b""):
                    size+=len(block)
                    if size>LIMIT: raise ValueError("원본 2 GiB 한도 초과")
                    h.update(block); out.write(block)
                out.flush(); os.fsync(out.fileno())
            sha=h.hexdigest()
            dest=self.object_path(sha,create=True)
            with self.db() as db:
                created=False
                if dest.exists() or dest.is_symlink():
                    if digest(dest)!=sha: raise ValueError("기존 객체 해시 손상. 복구가 필요합니다.")
                else:
                    os.chmod(temp,0o400)
                    os.link(temp,dest,follow_symlinks=False)
                    temp.unlink(); sync_dir(dest.parent); created=True
                db.execute("INSERT OR IGNORE INTO object VALUES (?,?)",(sha,size))
                db.execute("INSERT OR IGNORE INTO alias VALUES (?,?,?)",(sha,source.name,locator or str(source)))
            return sha,created
        finally:
            temp.unlink(missing_ok=True)
    def _destination(self,vault,domain,project,sha):
        vault=root_path(vault); distinct(self.root,vault)
        if domain=="personal":
            if project: raise ValueError("개인 RAW는 프로젝트 폴더가 아닙니다.")
            _,vid=check_personal(vault); parts=("raw","imports",sha)
        else:
            vid=knowledge_id(vault,create=True)
            if domain=="knowledge":
                if project: raise ValueError("공통 지식은 프로젝트와 분리합니다.")
                subdir(vault,"llm_wiki_knowledge","raw")
                parts=("llm_wiki_knowledge","raw","imports",sha)
            elif domain=="project":
                validate_project(project)
                registry=read_json(vault/"system/projects.json")
                if registry.get("projects",{}).get(project)!="Contributor":
                    raise ValueError("등록된 Contributor가 아닙니다.")
                subdir(vault,"llm_wiki_project","raw")
                parts=("llm_wiki_project","raw","inbox",project,"rawstore-"+sha)
            else: raise ValueError("지원되지 않는 정본 영역")
        return vault,vid,parts
    def ingest(self,source,vault,domain,project=None,*,locator=None,ocr=False,language="kor+eng"):
        # Check route before reading the user's file or creating an object.
        vault,vid,_=self._destination(vault,domain,project,"0"*64)
        src=Path(source).expanduser().absolute()
        # Files already exported inside Vaults must not be collected as fresh originals.
        if src.is_relative_to(vault) or any((p/"system/vault-structure-version.txt").exists()
                or (p/"system/personal-vault.json").exists() for p in src.parents):
            raise ValueError("Vault의 추출본을 원본으로 재접수하지 않습니다.")
        sha,created=self.preserve(src,locator)
        obj=self.object_path(sha)
        if digest(obj)!=sha: raise ValueError("원본 무결성 확인 실패")
        vault,vid,parts=self._destination(vault,domain,project,sha)
        # Existing exact bytes are fenced before a new cross-vault extraction.
        with self.db() as db:
            row=db.execute("SELECT * FROM route WHERE hash=?",(sha,)).fetchone()
            alias=db.execute("SELECT canonical FROM equivalent WHERE hash=?",(sha,)).fetchone()
            if alias or (row and (row["vault_id"],row["domain"],row["project"])!=(vid,domain,project or "")):
                return {"status":"already-routed","created_object":created}
            saved=dict(row) if row else None
        if saved and saved["status"]=="complete":
            return self.verify(vault,sha,expected_id=vid) | {"created_object":created,"duplicate":True}
        # The archived object has no extension: suffix comes from selected source name.
        text,info=extract(obj,src.suffix.lower(),ocr,language)
        if digest(obj)!=sha: raise ValueError("추출 중 원본 변경")
        if info.get("uncertain_pages"):
            # No irreversible routing reservation until operator resolves OCR/blank-page review.
            return {"status":"needs-page-review","sha256":sha,"created_object":created,"extraction":info}
        pieces=split_text(text)
        text_hash=hashlib.sha256(unicodedata.normalize("NFC",text).encode()).hexdigest()
        width=max(4,len(str(len(pieces))))
        files={f"part-{n:0{width}d}.md":hashlib.sha256(data).hexdigest() for n,data in enumerate(pieces,1)}
        manifest={"schema_version":1,"project":project,"batch_id":parts[-1],
                  "source":{"locator":"rawstore:sha256:"+sha,"revision":sha},
                  "request_id":None,"supersedes":None,"files":files,"extracted_sha256":hashlib.sha256(text.encode()).hexdigest(),
                  "normalized_text_sha256":text_hash,"part_order":list(files),"extraction":info}
        payload=json_bytes(manifest); record=payload.decode()
        # Reserve globally before materialization. Interrupted writes can resume only with exact inputs.
        with self.db() as db:
            row=db.execute("SELECT * FROM route WHERE hash=?",(sha,)).fetchone()
            equivalent=db.execute("SELECT * FROM route WHERE text_hash=?",(text_hash,)).fetchone()
            if equivalent and equivalent["hash"]!=sha:
                db.execute("INSERT OR IGNORE INTO equivalent VALUES (?,?)",(sha,equivalent["hash"]))
                return {"status":"equivalent-text","created_object":created}
            if row:
                if (row["vault_id"],row["domain"],row["project"])!=(vid,domain,project or ""):
                    return {"status":"already-routed","created_object":created}
                if row["manifest"]!=record:
                    raise ValueError("이전 추출 계획과 다릅니다. 기존 자료를 덮어쓰지 않습니다.")
            else:
                db.execute("INSERT INTO route VALUES (?,?,?,?,?,?,?,?)",
                           (sha,text_hash,vid,domain,project or "","/".join(parts),record,"pending"))
        with self.db() as db:
            folder=subdir(vault,*parts,create=True)
            # Preflight existing names so collisions never silently become part of a batch.
            expected=set(files)|{"manifest.json"}
            if set(p.name for p in folder.iterdir())-expected:
                raise ValueError("기존 배치에 예상하지 않은 파일이 있습니다.")
            for name,data in zip(files,pieces):
                existing=folder/name
                if (existing.exists() or existing.is_symlink()) and digest(existing)!=files[name]:
                    raise ValueError("기존 추출본 수정 발견")
            if (folder/"manifest.json").exists() and digest(folder/"manifest.json")!=hashlib.sha256(payload).hexdigest():
                raise ValueError("기존 매니페스트 수정 발견")
            for name,data in zip(files,pieces): publish(folder/name,data)
            publish(folder/"manifest.json",payload)
            db.execute("UPDATE route SET status='complete' WHERE hash=?",(sha,))
        return {"status":"complete","sha256":sha,"relative":"/".join(parts),"parts":len(files),
                "created_object":created,"extraction":info}
    def verify(self,vault,sha,expected_id=None):
        vault=root_path(vault); distinct(self.root,vault)
        vid=expected_id or (check_personal(vault)[1] if (vault/"system/personal-vault.json").is_file() else knowledge_id(vault))
        with self.db() as db:
            row=db.execute("SELECT * FROM route WHERE hash=? AND vault_id=?",(sha,vid)).fetchone()
            if not row or row["status"]!="complete": raise ValueError("이 Vault의 완료 자료가 아닙니다.")
            _,_,parts=self._destination(vault,row["domain"],row["project"] or None,sha)
            if "/".join(parts)!=row["relative"]: raise ValueError("매핑 불일치")
            folder=subdir(vault,*parts)
            manifest=json.loads(row["manifest"])
            if not isinstance(manifest.get("files"),dict) or any(not re.fullmatch(r"part-[0-9]{4,9}\.md",n) for n in manifest["files"]):
                raise ValueError("매니페스트 파일 이름 오류")
            if digest(self.object_path(sha))!=sha: raise ValueError("원본 해시 불일치")
            if digest(folder/"manifest.json")!=hashlib.sha256(json_bytes(manifest)).hexdigest(): raise ValueError("매니페스트 변경")
            if set(p.name for p in folder.iterdir())!=set(manifest["files"])|{"manifest.json"}:
                raise ValueError("배치 파일 구성 불일치")
            order=manifest.get("part_order")
            if not isinstance(order,list) or order!=sorted(manifest["files"]): raise ValueError("파트 순서 불일치")
            whole=hashlib.sha256()
            for name in order:
                with regular(folder/name) as f: data=f.read(CHARS_PER_PART*4+1)
                if hashlib.sha256(data).hexdigest()!=manifest["files"][name]: raise ValueError("추출본 해시 불일치")
                whole.update(data)
            if whole.hexdigest()!=manifest.get("extracted_sha256"): raise ValueError("전체 추출 해시 불일치")
        return {"status":"complete","sha256":sha,"relative":"/".join(parts),"parts":len(manifest["files"]),"verified":True,
                "manifest_sha256":hashlib.sha256(json_bytes(manifest)).hexdigest()}
    def inventory(self,vault):
        vault=root_path(vault); distinct(self.root,vault)
        vid=check_personal(vault)[1] if (vault/"system/personal-vault.json").is_file() else knowledge_id(vault)
        with self.db() as db:
            return [dict(row) for row in db.execute("SELECT hash,domain,relative,status FROM route WHERE vault_id=? ORDER BY hash",(vid,))]

    def assemble(self,vault,sha,output):
        result=self.verify(vault,sha)
        vault=root_path(vault); output=Path(output).expanduser().absolute()
        if any(output.is_relative_to(x) for x in (self.root,vault)) or any(
            (p/"system/vault-structure-version.txt").exists() or (p/"system/personal-vault.json").exists() or (p/".git").exists()
            for p in output.parents):
            raise ValueError("전체 MD의 선택 내보내기는 저장소 밖에서만 허용합니다.")
        folder=subdir(vault,*result["relative"].split("/"))
        manifest=read_json(folder/"manifest.json",limit=16*1024*1024)
        if hashlib.sha256(json_bytes(manifest)).hexdigest()!=result["manifest_sha256"]:
            raise ValueError("내보내기 시작 후 매니페스트가 변경됐습니다.")
        parts=[]
        for name in manifest["part_order"]:
            if not re.fullmatch(r"part-[0-9]{4,9}\.md",name): raise ValueError("파트 경로 오류")
            with regular(folder/name) as f: part=f.read(CHARS_PER_PART*4+1)
            if hashlib.sha256(part).hexdigest()!=manifest["files"][name]: raise ValueError("파트 해시 불일치")
            parts.append(part)
        data=b"".join(parts)
        if hashlib.sha256(data).hexdigest()!=manifest["extracted_sha256"]: raise ValueError("전체 추출 해시 불일치")
        if digest(folder/"manifest.json")!=result["manifest_sha256"]: raise ValueError("내보내기 도중 매니페스트 변경")
        return {"status":"assembled","sha256":publish(output,data),"bytes":len(data)}
    def recover_object(self,sha):
        """Explicitly recover only a known internal object-stage hardlink after an interrupted commit."""
        obj=self.object_path(sha)
        with self.db() as db, parent_fd(obj) as (parent,name):
            fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
            try:
                before=os.fstat(fd)
                if not stat.S_ISREG(before.st_mode) or before.st_nlink!=2:
                    raise ValueError("복구는 내부 staging 링크 하나가 확인된 객체만 허용합니다.")
                with os.fdopen(fd,"rb",closefd=False) as stream:
                    h=hashlib.sha256()
                    for block in iter(lambda:stream.read(1024*1024),b""): h.update(block)
                if h.hexdigest()!=sha: raise ValueError("원본 해시 불일치")
                with parent_fd(self.private/"placeholder") as (stage,_):
                    names=[]
                    for entry in os.listdir(stage):
                        if entry.startswith(".object-"):
                            try: info=os.stat(entry,dir_fd=stage,follow_symlinks=False)
                            except FileNotFoundError: continue
                            if stat.S_ISREG(info.st_mode) and os.path.samestat(info,before): names.append(entry)
                    if len(names)!=1 or os.fstat(fd).st_nlink!=2:
                        raise ValueError("확인되지 않은 링크는 자동 정리하지 않습니다.")
                    current=os.stat(name,dir_fd=parent,follow_symlinks=False)
                    staged=os.stat(names[0],dir_fd=stage,follow_symlinks=False)
                    if not os.path.samestat(current,before) or not os.path.samestat(staged,before):
                        raise ValueError("복구 중 경로가 변경됐습니다.")
                    same_parent(obj,parent)
                    os.unlink(names[0],dir_fd=stage); os.fsync(stage); os.fsync(parent)
                db.execute("INSERT OR IGNORE INTO object VALUES (?,?)",(sha,before.st_size))
            finally:
                os.close(fd)
        if digest(obj)!=sha: raise ValueError("복구 후 해시 검증 실패")
        return {"status":"recovered","sha256":sha}

    def catalog(self):
        """Operator-only local catalog; do not add its results to agent context or Git."""
        with self.db() as db:
            rows=[]
            for record in db.execute("""SELECT o.hash,o.size,COALESCE(r.status,CASE WHEN e.hash IS NOT NULL
                THEN 'equivalent-text' ELSE 'original-only' END) status FROM object o
                LEFT JOIN route r ON r.hash=o.hash LEFT JOIN equivalent e ON e.hash=o.hash ORDER BY o.hash"""):
                item=dict(record)
                item["file_names"]=[r[0] for r in db.execute("SELECT DISTINCT name FROM alias WHERE hash=? ORDER BY name",(item["hash"],))]
                rows.append(item)
            return rows

def configured(vault, init=False):
    from doctor import settings_file, read_settings, write_settings
    config=settings_file(); data=read_settings(config)
    vault=root_path(vault); raw=root_path(data["vaults"][str(vault)])
    distinct(vault,raw,config.parent)
    personal=data.get("personal",{}).get(str(vault))
    if personal: distinct(vault,raw,personal["path"],config.parent)
    binds=data.setdefault("rawstore_ids",{})
    expected=binds.get(str(raw))
    if init:
        current=marker(raw/MARKER,"rawstore") if expected else initialize(raw)
        if expected and expected!=current: raise ValueError("다른 외장 저장소입니다.")
        store=RawStore(raw,current)
        binds[str(raw)]=current; write_settings(config,data)
        return store,vault,personal
    if not expected: raise ValueError("기기에서 RawStore init을 먼저 실행하세요.")
    return RawStore(raw,expected),vault,personal

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vault",type=Path,default=Path.cwd())
    subs=parser.add_subparsers(dest="action",required=True)
    subs.add_parser("init")
    subs.add_parser("catalog",help="운영자 전용 전체 파일명/해시 목록(로컬만)")
    repair=subs.add_parser("recover-object",help="운영자: 강제 종료 후 확인된 내부 staging 링크만 복구")
    repair.add_argument("sha256")
    i=subs.add_parser("ingest"); i.add_argument("source",type=Path); i.add_argument("--domain",required=True,choices=("knowledge","project","personal")); i.add_argument("--project"); i.add_argument("--locator"); i.add_argument("--ocr",action="store_true"); i.add_argument("--language",default="kor+eng")
    v=subs.add_parser("verify"); v.add_argument("sha256"); v.add_argument("--personal",action="store_true")
    v=subs.add_parser("inventory"); v.add_argument("--personal",action="store_true")
    v=subs.add_parser("assemble"); v.add_argument("sha256"); v.add_argument("--output",type=Path,required=True); v.add_argument("--personal",action="store_true")
    args=parser.parse_args()
    try:
        store,vault,personal=configured(args.vault,args.action=="init")
        if args.action=="init":
            knowledge_id(vault,create=True); result={"status":"initialized","store_id":store.id}
        elif args.action=="catalog":
            result=store.catalog()
        elif args.action=="recover-object":
            result=store.recover_object(args.sha256)
        elif args.action=="ingest":
            if args.domain=="personal":
                if not personal or check_personal(personal["path"])[1]!=personal["id"]: raise ValueError("PersonalVault 등록 확인 필요")
                vault=Path(personal["path"])
            result=store.ingest(args.source,vault,args.domain,args.project,locator=args.locator,ocr=args.ocr,language=args.language)
        else:
            if args.personal:
                if not personal or check_personal(personal["path"])[1]!=personal["id"]: raise ValueError("PersonalVault 등록 확인 필요")
                vault=Path(personal["path"])
            if args.action=="verify": result=store.verify(vault,args.sha256)
            elif args.action=="assemble": result=store.assemble(vault,args.sha256,args.output)
            else: result=store.inventory(vault)
        print(json.dumps(result,ensure_ascii=False)); return 2 if isinstance(result,dict) and result.get("status")=="needs-page-review" else 0
    except (OSError,ValueError,KeyError,TypeError,sqlite3.Error,subprocess.SubprocessError) as e:
        print("원본 저장/추출 실패: "+type(e).__name__+(": "+str(e) if type(e) is ValueError else ""),file=sys.stderr); return 1
if __name__=="__main__":
    raise SystemExit(main())
