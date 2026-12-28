"""Vault 검토 후보와 승인된 문서를 로컬 SQLite에서 관리한다."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import stat
from uuid import uuid4


DOMAINS = {"llm_wiki_knowledge", "llm_wiki_project"}
TARGET_AREAS = {"wiki", "project"}
INSTRUCTION_FILES = {"agents.md", "claude.md", "skill.md"}
DECISIONS = {
    "approve": "applying",
    "reject": "rejected",
    "hold": "held",
    "request_changes": "changes_requested",
    "revoke": "revoked",
}
SCHEMA = """
CREATE TABLE IF NOT EXISTS candidates (
    id TEXT PRIMARY KEY,
    snapshot TEXT NOT NULL,
    generation INTEGER NOT NULL DEFAULT 0,
    source TEXT NOT NULL,
    source_hash TEXT NOT NULL,
    intake_id INTEGER,
    target TEXT NOT NULL,
    before_hash TEXT,
    before_content BLOB,
    proposed_hash TEXT NOT NULL,
    title TEXT NOT NULL,
    content BLOB NOT NULL,
    metadata TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    reason TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS candidates_snapshot ON candidates(snapshot);
CREATE INDEX IF NOT EXISTS candidates_status_target ON candidates(status, target);
CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY,
    candidate_id TEXT NOT NULL REFERENCES candidates(id),
    body TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY,
    candidate_id TEXT NOT NULL REFERENCES candidates(id),
    decision TEXT NOT NULL,
    actor TEXT NOT NULL DEFAULT 'user' CHECK (actor='user'),
    revision TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


class StoreError(ValueError):
    """요청 형식이나 Vault 경계가 올바르지 않다."""


class ConflictError(StoreError):
    """검토 시점과 현재 상태가 다르다."""


class NotFoundError(StoreError):
    """지정한 후보가 없다."""


def now():
    return datetime.now(timezone.utc).isoformat()


def required(value, label):
    if not isinstance(value, str) or not value.strip():
        raise StoreError(f"{label}을(를) 입력하세요.")
    return value.strip()


def path_parts(value, areas):
    if not isinstance(value, str):
        raise StoreError("Vault 상대 경로를 입력하세요.")
    parts = value.split("/")
    if (
        len(parts) < 3
        or parts[0] not in DOMAINS
        or parts[1] not in areas
        or any(
            not segment
            or segment.startswith(".")
            or segment != segment.rstrip(" .")
            or any(ord(char) < 32 or char in '\\:*?"<>|' for char in segment)
            for segment in parts
        )
    ):
        raise StoreError("허용된 Vault 영역의 상대 경로를 사용하세요.")
    if areas == TARGET_AREAS and (
        Path(parts[-1]).suffix.lower() != ".md" or parts[-1].casefold() in INSTRUCTION_FILES
    ):
        raise StoreError("일반 위키 Markdown 문서만 게시할 수 있습니다.")
    return parts


def revision(row):
    return f"{row['snapshot']}:{row['generation']}"


def signature(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def approved_metadata(row):
    metadata = json.loads(row["metadata"])
    for name in ("aliases", "tags", "entities", "related_documents", "supersedes"):
        values = metadata.get(name, [])
        metadata[name] = [v for v in values if isinstance(v, str)] if isinstance(values, list) else []
    for name in ("domain", "category", "project", "user_intent"):
        value = metadata.get(name)
        metadata[name] = value if isinstance(value, str) else None
    for name, fallback in (("source_id", row["source"]), ("source_type", "local"),
                           ("source_location", row["source"]), ("source_revision", row["source_hash"])):
        value = metadata.get(name)
        metadata[name] = value if isinstance(value, str) and value.strip() else fallback
    if row["intake_id"] is None:
        metadata["source_revision"] = row["source_hash"]
    confidence = metadata.get("confidence")
    metadata["confidence"] = confidence if type(confidence) in {int, float} and 0 <= confidence <= 1 else None
    metadata.update(
        document_id=sha256(row["target"].encode()).hexdigest(),
        candidate_id=row["id"],
        title=row["title"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        content_hash=row["proposed_hash"],
        approval_status="approved",
        verification_status="revision-checked",
    )
    return metadata


class Store:
    def __init__(self, root: Path, *, read_only: bool = False):
        if os.name != "posix" or not all(
            hasattr(os, flag) for flag in ("O_DIRECTORY", "O_NOFOLLOW", "O_NONBLOCK")
        ):
            raise StoreError("안전한 경로 검사를 지원하는 POSIX 환경이 필요합니다.")
        self.root = Path(root).resolve()
        self.read_only = read_only
        try:
            marker = self.root / "system/vault-structure-version.txt"
            matches = marker.is_file() and not marker.is_symlink() and bool(marker.read_text().strip())
            ignore = self.root / ".gitignore"
            ignored = ignore.is_file() and ".wiki-runtime/" in ignore.read_text().splitlines()
            directories = [(domain, area) for domain in DOMAINS for area in TARGET_AREAS | {"raw"}]
            if not matches or not ignored or not all(
                self.root.joinpath(domain, area).is_dir()
                and not self.root.joinpath(domain, area).is_symlink()
                and not self.root.joinpath(domain).is_symlink()
                for domain, area in directories
            ):
                raise StoreError("Vault 구조 표시, 표준 폴더와 로컬 저장소 제외 규칙을 확인하세요.")
        except OSError as error:
            raise StoreError("Vault 구조를 확인할 수 없습니다.") from error
        self.runtime = self.root / ".wiki-runtime"
        self.staging = self.runtime / "wiki-store-staging"
        self.db_path = self.runtime / "wiki-store.sqlite3"
        if not read_only:
            self.runtime.mkdir(mode=0o700, exist_ok=True)
        self._check_runtime()
        if not read_only:
            if not self.db_path.exists():
                try:
                    descriptor = os.open(self.db_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                except FileExistsError:
                    pass
                else:
                    os.close(descriptor)
            with self._transaction() as db:
                for statement in SCHEMA.split(";"):
                    if statement.strip():
                        db.execute(statement)

    def _check_runtime(self):
        paths = [(self.runtime, stat.S_ISDIR), (self.db_path, stat.S_ISREG)]
        paths.extend((self.db_path.with_name(self.db_path.name + suffix), stat.S_ISREG)
                     for suffix in ("-journal", "-wal", "-shm"))
        for path, allowed in paths:
            try:
                info = path.lstat()
            except FileNotFoundError:
                continue
            if (
                not allowed(info.st_mode)
                or info.st_uid != os.geteuid()
                or (path == self.runtime and info.st_mode & 0o022)
                or (path != self.runtime and (info.st_nlink != 1 or info.st_mode & 0o077))
            ):
                raise StoreError("로컬 검토 저장소의 경로 유형, 소유자와 접근 권한을 확인하세요.")

    @contextmanager
    def _transaction(self):
        self._check_runtime()
        if self.read_only and not self.db_path.exists():
            yield None
            return
        mode = "ro" if self.read_only else "rw"
        db = sqlite3.connect(f"{self.db_path.as_uri()}?mode={mode}", uri=True)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN" if self.read_only else "BEGIN IMMEDIATE")
            yield db
            db.commit()
        finally:
            db.close()

    @contextmanager
    def _parent(self, relative, *, create=False):
        parts = relative.split("/")
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        descriptor = os.open(self.root, flags)
        try:
            for segment in parts[:-1]:
                try:
                    child = os.open(segment, flags, dir_fd=descriptor)
                except FileNotFoundError:
                    if not create:
                        raise
                    try:
                        os.mkdir(segment, mode=0o700, dir_fd=descriptor)
                        os.fsync(descriptor)
                    except FileExistsError:
                        pass
                    child = os.open(segment, flags, dir_fd=descriptor)
                os.close(descriptor)
                descriptor = child
            yield descriptor, parts[-1]
        finally:
            os.close(descriptor)

    def _read_at(self, parent, name, *, keep=False):
        try:
            descriptor = os.open(
                name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent
            )
        except FileNotFoundError:
            return None, None, None
        digest = sha256()
        data = bytearray() if keep else None
        initial = os.fstat(descriptor)
        if not stat.S_ISREG(initial.st_mode) or not initial.st_mode & 0o444:
            os.close(descriptor)
            raise StoreError("읽을 수 있는 일반 파일만 사용할 수 있습니다.")
        with os.fdopen(descriptor, "rb") as stream:
            while chunk := stream.read(65536):
                digest.update(chunk)
                if data is not None:
                    data.extend(chunk)
            resolved = os.stat(name, dir_fd=parent, follow_symlinks=False)
            if signature(initial) != signature(resolved) or signature(initial) != signature(os.fstat(stream.fileno())):
                raise ConflictError("읽는 중 파일이 변경되었습니다.")
        return digest.hexdigest(), bytes(data) if data is not None else None, initial.st_mode

    def _file(self, relative, *, keep=False):
        try:
            with self._parent(relative) as (descriptor, name):
                result = self._read_at(descriptor, name, keep=keep)
                with self._parent(relative) as (current, _name):
                    if not os.path.samestat(os.fstat(current), os.fstat(descriptor)):
                        raise ConflictError("읽는 중 파일의 상위 경로가 변경되었습니다.")
                return result
        except FileNotFoundError:
            return None, None, None

    def _ensure_write(self):
        if self.read_only:
            raise StoreError("이 검토 저장소는 읽기 전용입니다.")

    def submit(
        self, source: str, target: str, title: str, content: str,
        metadata: dict | None = None, *, intake_id: int | None = None,
    ):
        """원본과 게시 명세를 고정해 새 검토 후보를 접수한다."""
        path_parts(source, {"raw"})
        path_parts(target, TARGET_AREAS)
        if not isinstance(content, str) or not content.strip():
            raise StoreError("게시할 Markdown 내용을 입력하세요.")
        return self._submit(source, target, title, content.encode(), metadata, intake_id)

    def migrate(self, path: str, title: str, metadata: dict | None = None):
        """기존 위키 문서를 바이트 변경 없이 별도의 승인 후보로 접수한다."""
        path_parts(path, TARGET_AREAS)
        return self._submit(path, path, title, None, metadata, None)

    def _intake_record(self, intake_id, relative, source_hash):
        database = self.runtime / "intake.sqlite3"
        try:
            info = database.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise StoreError("수집 등록 정보의 경로가 올바르지 않습니다.")
            db = sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)
            db.row_factory = sqlite3.Row
            try:
                row = db.execute(
                    """SELECT q.source,q.scope,q.item,q.version,q.attributes FROM queue q
                       JOIN source s ON q.source=s.name AND q.scope=s.scope
                       WHERE q.id=? AND q.path=? AND q.hash=? AND s.enabled=1
                         AND q.status IN ('running', 'proposed')
                         AND NOT EXISTS (SELECT 1 FROM queue newer WHERE newer.source=q.source
                           AND newer.scope=q.scope AND newer.item=q.item AND newer.id>q.id)""",
                    (intake_id, relative, source_hash),
                ).fetchone()
            finally:
                db.close()
        except (OSError, sqlite3.Error) as error:
            raise StoreError("수집 범위와 원본 버전을 확인할 수 없습니다.") from error
        if row is None:
            raise StoreError("현재 허용된 수집 범위의 원본 버전이 아닙니다.")
        from wiki_intake import check_scope
        from wiki_managed_raw import metadata as managed_metadata
        try:
            attributes=json.loads(row["attributes"])
            managed=managed_metadata(self.root,relative,source_hash)
            if managed and any(attributes.get(k)!=v for k,v in managed.items()):
                raise ValueError("RawStore 매니페스트가 변경됐습니다.")
            check_scope(row["source"], row["scope"], relative, row["item"], row["version"],source_hash,attributes)
        except (ValueError,OSError) as error:
            raise StoreError("수집 범위 또는 검증 기록이 유효하지 않습니다.") from error
        return row

    def _submit(self, source, target, title, content, metadata, intake_id):
        self._ensure_write()
        title = required(title, "제목")
        if metadata is not None and not isinstance(metadata, dict):
            raise StoreError("메타데이터는 JSON 객체로 입력하세요.")
        if intake_id is not None and (type(intake_id) is not int or intake_id < 1):
            raise StoreError("수집 대기열의 항목 번호를 확인하세요.")
        with self._transaction() as db:
            try:
                source_hash = self._file(source)[0]
                before_hash, before_content, _mode = self._file(target, keep=True)
            except OSError as error:
                raise StoreError("원본 또는 게시 대상을 안전하게 읽을 수 없습니다.") from error
            if source_hash is None:
                raise StoreError("원본 파일을 읽을 수 없습니다.")
            metadata = dict(metadata or {})
            from wiki_managed_raw import metadata as managed_metadata
            try:
                metadata.update(managed_metadata(self.root,source,source_hash))
            except (ValueError,OSError) as error:
                raise StoreError("RawStore 원본 배치 검증 실패") from error
            if intake_id is not None:
                intake = self._intake_record(intake_id, source, source_hash)
                metadata.update(
                    source_type=intake["source"], source_scope=intake["scope"],
                    source_id=intake["item"], source_revision=intake["version"],
                )
            try:
                metadata = json.dumps(metadata, ensure_ascii=False, sort_keys=True, allow_nan=False)
            except (TypeError, ValueError) as error:
                raise StoreError("메타데이터는 JSON 값만 사용할 수 있습니다.") from error
            if content is None:
                if source_hash != before_hash or before_content is None:
                    raise ConflictError("이전할 기존 문서의 버전을 확인하세요.")
                try:
                    before_content.decode()
                except UnicodeDecodeError as error:
                    raise StoreError("이전 대상은 UTF-8 Markdown 파일이어야 합니다.") from error
                content = before_content
            proposed_hash = sha256(content).hexdigest()
            approved = db.execute(
                """SELECT * FROM candidates WHERE status='approved' AND source=? AND source_hash=?
                AND target=? AND proposed_hash=? AND title=? AND metadata=? AND intake_id IS ?""",
                (source, source_hash, target, proposed_hash, title, metadata, intake_id),
            ).fetchone()
            if approved is not None and before_hash == proposed_hash:
                return self._describe(db, approved)
            snapshot = sha256(json.dumps(
                [source, source_hash, intake_id, target, before_hash, proposed_hash, title, metadata],
                ensure_ascii=False,
            ).encode()).hexdigest()
            existing = db.execute(
                """SELECT * FROM candidates WHERE snapshot=? AND status IN
                ('pending', 'held', 'changes_requested', 'applying', 'approved')
                ORDER BY created_at DESC LIMIT 1""",
                (snapshot,),
            ).fetchone()
            if existing is not None:
                return self._describe(db, self._refresh(db, existing))
            candidate_id = uuid4().hex
            timestamp = now()
            db.execute(
                """INSERT INTO candidates
                (id,snapshot,source,source_hash,intake_id,target,before_hash,before_content,
                 proposed_hash,title,content,metadata,created_at,updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (candidate_id, snapshot, source, source_hash, intake_id, target, before_hash, before_content,
                 proposed_hash, title, content, metadata, timestamp, timestamp),
            )
            return self._describe(db, self._get(db, candidate_id))

    def _get(self, db, candidate_id):
        row = None if db is None else db.execute(
            "SELECT * FROM candidates WHERE id=?", (candidate_id,)
        ).fetchone()
        if row is None:
            raise NotFoundError("검토 후보를 찾을 수 없습니다.")
        return row

    def _describe(self, db, row):
        result = {key: row[key] for key in (
            "id", "source", "source_hash", "target", "before_hash", "proposed_hash", "title",
            "status", "reason", "created_at", "updated_at",
        )}
        result["before_content"] = (
            row["before_content"].decode(errors="replace") if row["before_content"] is not None else None
        )
        result["content"] = row["content"].decode()
        result["metadata"] = json.loads(row["metadata"])
        result["source_revision"] = (
            result["metadata"]["source_revision"] if row["intake_id"] is not None else row["source_hash"]
        )
        result["revision"] = revision(row)
        result["comments"] = [dict(comment) for comment in db.execute(
            "SELECT id,body,created_at FROM comments WHERE candidate_id=? ORDER BY id", (row["id"],)
        )]
        result["decisions"] = [dict(decision) for decision in db.execute(
            "SELECT id,decision,actor,revision,reason,created_at FROM decisions WHERE candidate_id=? ORDER BY id",
            (row["id"],),
        )]
        return result

    def _status(self, db, row, status, reason=None):
        changes = {
            "status": status, "reason": reason,
            "generation": row["generation"] + 1, "updated_at": now(),
        }
        if not self.read_only:
            db.execute(
                "UPDATE candidates SET status=?, reason=?, generation=?, updated_at=? WHERE id=?",
                (status, reason, changes["generation"], changes["updated_at"], row["id"]),
            )
        return dict(row) | changes

    def _approve(self, db, row):
        if self.read_only:
            return row
        db.execute(
            """UPDATE candidates SET status='superseded', generation=generation+1, updated_at=?
               WHERE target=? AND status='approved' AND id<>?""",
            (now(), row["target"], row["id"]),
        )
        return self._status(db, row, "approved")

    def _refresh(self, db, row):
        status = row["status"]
        if status not in {"pending", "held", "changes_requested", "approved", "applying"}:
            return row
        try:
            source_hash = self._file(row["source"])[0]
            target_hash = self._file(row["target"])[0]
        except (OSError, StoreError):
            return self._status(db, row, "stale", "원본 또는 게시 대상을 안전하게 읽을 수 없습니다.")
        if source_hash != row["source_hash"]:
            return self._status(db, row, "stale", "원본의 내용 또는 읽기 권한이 변경되었습니다.")
        try:
            from wiki_managed_raw import metadata as managed_metadata
            managed=managed_metadata(self.root,row["source"],source_hash)
            saved=json.loads(row["metadata"])
            if managed and any(saved.get(k)!=v for k,v in managed.items()): raise ValueError("RawStore 매니페스트 변경")
        except (ValueError,OSError):
            return self._status(db,row,"stale","RawStore 매니페스트 또는 추출본 변경")
        if row["intake_id"] is not None:
            try:
                self._intake_record(row["intake_id"], row["source"], source_hash)
            except StoreError:
                return self._status(db, row, "stale", "수집 범위의 권한 또는 원본 리비전이 변경되었습니다.")
        if status in {"approved", "applying"} and target_hash == row["proposed_hash"]:
            return self._approve(db, row) if status == "applying" else row
        if status == "approved" or target_hash != row["before_hash"]:
            return self._status(db, row, "stale", "게시 대상의 내용이 검토 시점과 다릅니다.")
        return row

    def candidates(self):
        with self._transaction() as db:
            if db is None:
                return []
            for row in db.execute("SELECT * FROM candidates WHERE status='applying'").fetchall():
                self._refresh(db, row)
            rows = db.execute("SELECT * FROM candidates ORDER BY created_at DESC,id DESC").fetchall()
            return [self._describe(db, self._refresh(db, row)) for row in rows]

    def candidate(self, candidate_id):
        with self._transaction() as db:
            return self._describe(db, self._refresh(db, self._get(db, candidate_id)))

    def add_comment(self, candidate_id, comment, expected_revision=None):
        self._ensure_write()
        comment = required(comment, "댓글")
        with self._transaction() as db:
            row = self._refresh(db, self._get(db, candidate_id))
            if expected_revision is not None and expected_revision != revision(row):
                raise ConflictError("후보가 변경되었습니다. 새로 고침한 뒤 댓글을 남겨 주세요.")
            db.execute(
                "INSERT INTO comments(candidate_id,body,created_at) VALUES (?,?,?)",
                (candidate_id, comment, now()),
            )
            db.execute("UPDATE candidates SET generation=generation+1 WHERE id=?", (candidate_id,))
            return self._describe(db, self._get(db, candidate_id))

    def decide(self, candidate_id, decision, comment, expected_revision):
        """인증된 운영자의 결정을 기록하고 승인된 후보의 게시를 완료한다."""
        self._ensure_write()
        if not isinstance(decision, str) or decision not in DECISIONS:
            raise StoreError("지원하지 않는 검토 결정입니다.")
        comment = required(comment, "결정 이유")
        problem = None
        with self._transaction() as db:
            row = self._refresh(db, self._get(db, candidate_id))
            status = row["status"]
            allowed = {"approved", "applying"} if decision == "revoke" else {
                "pending", "held", "changes_requested",
            }
            if decision == "approve":
                allowed.add("applying")
            if expected_revision != revision(row) or status not in allowed:
                problem = "후보 상태가 변경되었습니다. 현재 원본과 게시 대상을 다시 검토하세요."
            else:
                db.execute(
                    "INSERT INTO decisions(candidate_id,decision,revision,reason,created_at) VALUES (?,?,?,?,?)",
                    (candidate_id, decision, expected_revision, comment, now()),
                )
                row = self._status(db, row, DECISIONS[decision], comment)
                if decision != "approve":
                    return self._describe(db, row)
        if problem:
            raise ConflictError(problem)
        return self._apply(candidate_id)

    def _apply(self, candidate_id):
        problem = None
        with self._transaction() as db:
            row = self._refresh(db, self._get(db, candidate_id))
            if row["status"] == "applying":
                try:
                    self._publish(row)
                except (FileExistsError, ConflictError):
                    row = self._status(db, row, "stale", "게시 직전에 원본 또는 게시 대상이 변경되었습니다.")
                except OSError as error:
                    raise StoreError("게시를 완료하지 못했습니다. 현재 파일과 기존 결정을 확인하세요.") from error
                else:
                    row = self._refresh(db, self._get(db, candidate_id))
            if row["status"] != "approved":
                problem = "원본 또는 게시 대상이 변경되어 승인을 완료할 수 없습니다."
            else:
                return self._describe(db, row)
        raise ConflictError(problem)

    def _publish(self, row):
        target = row["target"]
        self.staging.mkdir(mode=0o700, exist_ok=True)
        with self._parent(target, create=True) as (parent, name), self._staging_dir() as staging:
            temporary = f".wiki-review-{row['id']}-{uuid4().hex}.tmp"
            descriptor = os.open(
                temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=staging
            )
            try:
                with os.fdopen(descriptor, "wb") as stream:
                    stream.write(row["content"])
                    stream.flush()
                    current_hash, _bytes, mode = self._read_at(parent, name)
                    if mode is not None:
                        os.fchmod(stream.fileno(), stat.S_IMODE(mode) & 0o777)
                    os.fsync(stream.fileno())
                with self._parent(target) as (current_parent, _name):
                    if not os.path.samestat(os.fstat(current_parent), os.fstat(parent)):
                        raise ConflictError("게시 대상의 상위 경로가 변경되었습니다.")
                if (
                    current_hash != row["before_hash"]
                    or self._file(row["source"])[0] != row["source_hash"]
                    or self._read_at(parent, name)[0] != row["before_hash"]
                ):
                    raise ConflictError("게시 직전에 원본 또는 대상 파일이 변경되었습니다.")
                try:
                    from wiki_managed_raw import metadata as managed_metadata
                    managed=managed_metadata(self.root,row["source"],row["source_hash"])
                    saved=json.loads(row["metadata"])
                    if managed and any(saved.get(k)!=v for k,v in managed.items()): raise ValueError("RawStore 매니페스트 변경")
                except (ValueError,OSError) as error:
                    raise ConflictError("게시 직전 RawStore 배치 검증 실패") from error
                if row["intake_id"] is not None:
                    try:
                        self._intake_record(row["intake_id"], row["source"], row["source_hash"])
                    except StoreError as error:
                        raise ConflictError("게시 직전에 수집 범위의 권한 또는 원본 리비전이 변경되었습니다.") from error
                if current_hash is None:
                    os.link(temporary, name, src_dir_fd=staging, dst_dir_fd=parent, follow_symlinks=False)
                else:
                    os.replace(temporary, name, src_dir_fd=staging, dst_dir_fd=parent)
                os.fsync(parent)
            finally:
                try:
                    os.unlink(temporary, dir_fd=staging)
                except FileNotFoundError:
                    pass
                os.fsync(staging)

    @contextmanager
    def _staging_dir(self):
        with self._parent(".wiki-runtime/wiki-store-staging/placeholder") as (descriptor, _name):
            info = os.fstat(descriptor)
            if info.st_mode & 0o077 or info.st_uid != os.geteuid():
                raise StoreError("로컬 게시 준비 폴더의 소유자와 권한을 확인하세요.")
            yield descriptor

    def approved_documents(self):
        """현재 읽을 수 있고 파일 버전과 승인 기록이 일치하는 문서를 반환한다."""
        with self._transaction() as db:
            if db is None:
                return []
            applying = db.execute("SELECT * FROM candidates WHERE status='applying'").fetchall()
            for row in applying:
                self._refresh(db, row)
            rows = db.execute(
                "SELECT * FROM candidates WHERE status='approved' ORDER BY updated_at DESC,id DESC"
            ).fetchall()
            approved = []
            for row in rows:
                row = self._refresh(db, row)
                if row["status"] == "approved":
                    approved.append({
                        "id": row["id"], "path": row["target"], "title": row["title"],
                        "content": row["content"].decode(), "metadata": json.loads(row["metadata"]),
                        "document_metadata": approved_metadata(row),
                        "hash": row["proposed_hash"], "updated_at": row["updated_at"],
                        "revision": row["snapshot"],
                    })
            return approved
