"""Local-only filesystem primitives for the personal and original stores."""
from __future__ import annotations
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile
import time
from uuid import uuid4

def root_path(value):
    path = Path(value).expanduser().absolute()
    if path.is_symlink():
        raise ValueError("저장소 루트에 심볼릭 링크를 사용할 수 없습니다.")
    return path.resolve(strict=True)

def distinct(*roots):
    roots = [Path(p).resolve() for p in roots if p is not None]
    for i, a in enumerate(roots):
        if any(a.is_relative_to(b) or b.is_relative_to(a) or
               (a.exists() and b.exists() and a.samefile(b)) for b in roots[:i]):
            raise ValueError("저장소 경로가 겹칩니다.")

def outside_git(root):
    if any((p / ".git").exists() or (p / ".git").is_symlink() for p in (root, *root.parents)):
        raise ValueError("개인 원본 저장소는 Git 작업 트리 밖이어야 합니다.")

def directory(path, create=False, private=False):
    path = Path(path)
    if create:
        if not path.parent.is_dir() or path.parent.is_symlink():
            raise ValueError("상위 폴더가 실제 디렉터리가 아닙니다.")
        try:
            path.mkdir(mode=0o700)
        except FileExistsError:
            pass
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError("실제 디렉터리가 필요합니다.")
    if private and os.name == "posix" and (info.st_uid != os.geteuid() or info.st_mode & 0o077):
        raise ValueError("개인 저장 디렉터리는 운영자 전용 권한(0700)이 필요합니다.")
    return path

def subdir(root, *parts, create=False):
    current = root
    for part in parts:
        if not isinstance(part, str) or part in {"", ".", ".."} or "/" in part or "\\" in part or ":" in part:
            raise ValueError("안전한 단일 경로 요소가 필요합니다.")
        current = directory(current / part, create=create)
    return current

def _stamp(st):
    return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)

@contextmanager
def parent_fd(path):
    path=Path(path).absolute()
    if os.name!="posix" or not hasattr(os,"O_NOFOLLOW"):
        raise ValueError("안전한 POSIX 파일 시스템이 필요합니다.")
    if ".." in path.parts:
        raise ValueError("상대 상위 경로를 허용하지 않습니다.")
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
    fd=os.open(path.anchor,flags)
    try:
        for part in path.parts[1:-1]:
            child=os.open(part,flags,dir_fd=fd)
            os.close(fd); fd=child
        yield fd,path.name
    finally:
        os.close(fd)

def same_parent(path, fd):
    with parent_fd(path) as (current,_):
        if not os.path.samestat(os.fstat(current),os.fstat(fd)):
            raise ValueError("상위 경로가 변경되었습니다.")

@contextmanager
def regular(path):
    path=Path(path).absolute()
    with parent_fd(path) as (parent,name):
        fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
        try:
            before=os.fstat(fd)
            if not stat.S_ISREG(before.st_mode) or before.st_nlink!=1:
                raise ValueError("일반 단일 링크 파일만 접수할 수 있습니다.")
            same_parent(path,parent)
            with os.fdopen(fd,"rb",closefd=False) as source:
                yield source
            same_parent(path,parent)
            if _stamp(before)!=_stamp(os.fstat(fd)) or _stamp(before)!=_stamp(os.stat(name,dir_fd=parent,follow_symlinks=False)):
                raise ValueError("읽기 중 파일이 변경되었습니다.")
        finally:
            os.close(fd)

def digest(path):
    h = hashlib.sha256()
    with regular(path) as f:
        for data in iter(lambda: f.read(1024*1024), b""):
            h.update(data)
    return h.hexdigest()

def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)

def publish(path, data):
    """Publish without overwrite, using pinned parent descriptors."""
    path=Path(path).absolute()
    expected=hashlib.sha256(data).hexdigest()
    with parent_fd(path) as (parent,name):
        def hash_existing():
            fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
            try:
                before=os.fstat(fd)
                if not stat.S_ISREG(before.st_mode) or before.st_nlink!=1:
                    raise ValueError("기존 파일 형식 오류")
                with os.fdopen(fd,"rb",closefd=False) as f:
                    h=hashlib.sha256()
                    for block in iter(lambda:f.read(1024*1024),b""): h.update(block)
                if _stamp(before)!=_stamp(os.fstat(fd)): raise ValueError("기존 파일 변경")
                return h.hexdigest()
            finally: os.close(fd)
        try:
            previous=hash_existing()
        except FileNotFoundError:
            previous=None
        if previous is not None:
            if previous!=expected: raise ValueError("기존 파일이 다릅니다.")
            same_parent(path,parent)
            return expected
        temp=".stage-"+uuid4().hex
        fd=os.open(temp,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600,dir_fd=parent)
        try:
            with os.fdopen(fd,"wb") as f:
                f.write(data); f.flush(); os.fsync(f.fileno())
            same_parent(path,parent)
            try:
                os.link(temp,name,src_dir_fd=parent,dst_dir_fd=parent,follow_symlinks=False)
            except FileExistsError:
                if hash_existing()!=expected: raise ValueError("동시 생성된 파일과 충돌")
            os.unlink(temp,dir_fd=parent)
            os.fsync(parent)
            same_parent(path,parent)
            return expected
        finally:
            try: os.unlink(temp,dir_fd=parent)
            except FileNotFoundError: pass

def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()

def read_json(path, limit=1024*1024):
    with regular(path) as stream:
        data = stream.read(limit+1)
    if len(data)>limit:
        raise ValueError("메타데이터 한도 초과")
    return json.loads(data)

def private_db(path,create=True):
    if create and not path.exists() and not path.is_symlink():
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
        except FileExistsError:
            pass
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or (os.name == "posix" and
            (info.st_uid != os.geteuid() or info.st_mode & 0o077)):
        raise ValueError("개인 DB는 운영자 전용 일반 파일이어야 합니다.")
    # SQLite may open sidecars automatically.
    for suffix in ("-journal", "-wal", "-shm"):
        side = Path(str(path)+suffix)
        try:
            st=side.lstat()
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or (os.name == "posix" and
                (st.st_uid != os.geteuid() or st.st_mode & 0o077)):
            raise ValueError("안전하지 않은 SQLite 보조 파일")
    return path

def marker(path, kind, initialize=False):
    if initialize and not path.exists() and not path.is_symlink():
        try:
            publish(path, json_bytes({"schema": 1, "kind": kind, "id": uuid4().hex}))
        except ValueError:
            if not path.is_file():
                raise
    for attempt in range(20):
        try:
            x=read_json(path)
            break
        except (ValueError,FileNotFoundError):
            if not initialize or attempt==19: raise
            time.sleep(0.01)
    if (not isinstance(x, dict) or set(x) != {"schema","kind","id"} or x["schema"] != 1
            or x["kind"] != kind or not isinstance(x["id"], str)
            or len(x["id"]) != 32 or any(c not in "0123456789abcdef" for c in x["id"])):
        raise ValueError("저장소 식별자가 올바르지 않습니다.")
    return x["id"]
