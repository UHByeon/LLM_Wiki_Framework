"""허용된 원본을 수집해 로컬 처리 대기열에 추가한다."""
from __future__ import annotations

import argparse
from contextlib import closing, contextmanager
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import uuid


SOURCES = frozenset(("gmail", "drive", "github", "notion", "zotero", "youtube", "pdf", "local"))
RAW = ("llm_wiki_knowledge/raw", "llm_wiki_project/raw")
MAX_BYTES = 8 * 1024 * 1024
SCHEMA = """
CREATE TABLE IF NOT EXISTS source (
  name TEXT NOT NULL, scope TEXT NOT NULL, enabled INTEGER NOT NULL,
  item_limit INTEGER NOT NULL, cursor TEXT, last_success INTEGER,
  PRIMARY KEY(name, scope)
);
"""
QUEUE_SCHEMA = """
CREATE TABLE IF NOT EXISTS queue (
  id INTEGER PRIMARY KEY, source TEXT NOT NULL, scope TEXT NOT NULL,
  item TEXT NOT NULL, version TEXT NOT NULL, path TEXT NOT NULL, hash TEXT NOT NULL,
  attributes TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
  attempts INTEGER NOT NULL DEFAULT 0, available INTEGER NOT NULL DEFAULT 0,
  lease TEXT, expires INTEGER, error TEXT, candidate TEXT
);
"""


def raw_file(root: Path, relative: str) -> Path:
    parts = PurePosixPath(relative)
    if str(parts) != relative or parts.is_absolute() or ".." in parts.parts:
        raise ValueError("정규화된 Vault 상대 경로가 필요합니다.")
    if not any(parts.is_relative_to(base) and relative != base for base in RAW):
        raise ValueError("원본은 Vault의 raw 영역에 있어야 합니다.")
    path = root.joinpath(*parts.parts)
    if any(p.is_symlink() for p in (path, *path.parents) if p != root and p.is_relative_to(root)):
        raise ValueError("원본의 심볼릭 링크는 허용하지 않습니다.")
    if not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise ValueError("원본이 없거나 크기 제한을 초과했습니다.")
    return path


def fingerprint(path: Path) -> str:
    with path.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("원본 크기 제한을 초과했습니다.")
    return hashlib.sha256(data).hexdigest()


def check_scope(name, scope, relative, item, version, data_hash, attributes):
    """Verify structured scope and on-disk boundary again at receipt and approval."""
    path = PurePosixPath(relative)
    if scope.lstrip().startswith("{"):
        from wiki_sources import normalize_scope
        approved = normalize_scope(name, json.loads(scope))
        base = PurePosixPath(approved["mirror_root"])
        if attributes.get("_validated_export") is not True:
            raise ValueError("구조화된 범위는 출처 어댑터에서 검증해야 합니다.")
        if name == "pdf":
            start, end = attributes.get("page_start"), attributes.get("page_end")
            if (type(start) is not int or type(end) is not int
                    or not approved["page_start"] <= start <= end <= approved["page_end"]
                    or end - start >= 100 or item != f'{approved["document_id"]}:{start}-{end}'
                    or version != data_hash):
                raise ValueError("승인된 PDF 페이지 범위 또는 버전을 벗어났습니다.")
        elif name == "local" and (item != relative or version != data_hash):
            raise ValueError("로컬 원본 경로 또는 해시가 일치하지 않습니다.")
    elif name in {"local", "pdf"} and any(PurePosixPath(scope).is_relative_to(raw) for raw in RAW):
        base = PurePosixPath(scope)
        if str(base) != scope or ".." in base.parts:
            raise ValueError("정규화된 raw 디렉터리를 지정하세요.")
    else:
        # Historical opaque scopes are trusted in-process imports, not provider validation.
        return
    if path == base or not path.is_relative_to(base):
        raise ValueError("승인된 raw 디렉터리 범위를 벗어났습니다.")
    if name == "pdf" and path.suffix.lower() != ".pdf":
        raise ValueError("PDF 원본만 허용합니다.")
    if name == "local" and path.suffix.lower() not in {".md", ".txt"}:
        raise ValueError("로컬 텍스트 원본만 허용합니다.")


class Intake:
    def __init__(self, root: Path):
        self.root = root.resolve(strict=True)
        marker = self.root / "system/vault-structure-version.txt"
        if not marker.is_file() or marker.is_symlink():
            raise ValueError("Vault 구조 버전 파일을 확인하세요.")
        runtime = self.root / ".wiki-runtime"
        self.db_path = runtime / "intake.sqlite3"
        if runtime.is_symlink() or self.db_path.is_symlink():
            raise ValueError("로컬 운영 경로의 심볼릭 링크는 허용하지 않습니다.")
        runtime.mkdir(mode=0o700, exist_ok=True)
        with closing(self.connect()) as db:
            db.executescript(SCHEMA + QUEUE_SCHEMA)
            # Migrate the RC queue without changing IDs referenced by approval records.
            with db:
                db.execute("BEGIN IMMEDIATE")
                if any(index["origin"] == "u" for index in db.execute("PRAGMA index_list(queue)")):
                    db.execute("ALTER TABLE queue RENAME TO queue_previous")
                    db.execute(QUEUE_SCHEMA)
                    db.execute("INSERT INTO queue SELECT * FROM queue_previous")
                    db.execute("DROP TABLE queue_previous")
                db.execute("CREATE INDEX IF NOT EXISTS queue_identity_latest ON queue(source,scope,item,id)")

    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.db_path, timeout=15)
        db.row_factory = sqlite3.Row
        return db

    @contextmanager
    def transaction(self):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def configure(self, name: str, scope: str, enabled: bool, item_limit: int = 100):
        if name not in SOURCES or not isinstance(scope, str) or not scope.strip():
            raise ValueError("알려진 출처와 운영자가 선택한 범위를 지정하세요.")
        if not 1 <= item_limit <= 1000:
            raise ValueError("수집 한도는 1~1000건이어야 합니다.")
        with self.transaction() as db:
            db.execute(
                "INSERT INTO source VALUES (?, ?, ?, ?, NULL, NULL) "
                "ON CONFLICT(name,scope) DO UPDATE SET enabled=excluded.enabled,item_limit=excluded.item_limit",
                (name, scope, int(enabled), item_limit),
            )

    def receive(self, name: str, scope: str, items: list[dict], previous: str | None, cursor: str | None,
                *, complete: bool, validated_export: bool = False) -> int:
        if not isinstance(items, list) or len(items) > 1000:
            raise ValueError("수집 페이지는 최대 1000개 항목입니다.")
        if any(value is not None and (not isinstance(value, str) or len(value) > 1024)
               for value in (previous, cursor)):
            raise ValueError("페이지 커서 형식이 잘못됐습니다.")
        structured = scope.lstrip().startswith("{")
        if structured and not validated_export:
            raise ValueError("구조화된 범위는 wiki_sources.py로 접수하세요.")
        staged = []
        for entry in items:
            item, version, relative = (entry[k] for k in ("id", "revision", "path"))
            if not all(isinstance(v, str) and 0 < len(v.strip()) <= 1024 for v in (item, version, relative)):
                raise ValueError("자료 ID, 버전, 원본 경로가 필요합니다.")
            path = raw_file(self.root, relative)
            data_hash = fingerprint(path)
            if entry.get("expected_hash") is not None and entry["expected_hash"] != data_hash:
                raise ValueError("내보내기에서 확인한 원본 해시가 변경됐습니다.")
            fields = {k: entry[k] for k in ("request_id", "project", "source_location", "type")
                      if isinstance(entry.get(k), str)}
            if any(len(v) > 1024 for v in fields.values()):
                raise ValueError("출처 메타데이터 길이 제한을 초과했습니다.")
            if "page_start" in entry or "page_end" in entry:
                start, end = entry.get("page_start"), entry.get("page_end")
                if (name != "pdf" or type(start) is not int or type(end) is not int
                        or not 1 <= start <= end <= 10000 or end - start >= 100):
                    raise ValueError("허용된 PDF 페이지 범위를 확인하세요.")
                fields.update(page_start=start, page_end=end)
            from wiki_managed_raw import metadata as managed_metadata
            fields.update(managed_metadata(self.root,relative,data_hash))
            if structured:
                fields["_validated_export"] = True
            check_scope(name, scope, relative, item, version, data_hash, fields)
            staged.append((name, scope, item, version, relative, data_hash, json.dumps(fields)))
        with self.transaction() as db:
            state = db.execute("SELECT * FROM source WHERE name=? AND scope=?", (name, scope)).fetchone()
            if state is None or not state["enabled"]:
                raise ValueError("활성화된 출처 범위만 접수할 수 있습니다.")
            if state["cursor"] != previous or len(items) > state["item_limit"]:
                raise ValueError("커서가 최신 상태와 다르거나 수집 한도를 초과했습니다.")
            if not complete and (cursor is None or cursor == previous):
                raise ValueError("완료되지 않은 페이지에는 진행한 다음 커서가 필요합니다.")
            before = db.total_changes
            for row in staged:
                latest = db.execute(
                    "SELECT version,path,hash,attributes FROM queue WHERE source=? AND scope=? AND item=? "
                    "ORDER BY id DESC LIMIT 1", row[:3]).fetchone()
                same_evidence = (latest is not None and (latest["path"], latest["hash"],
                                 json.loads(latest["attributes"])) == (row[4], row[5], json.loads(row[6])))
                if same_evidence and latest["version"] == row[3]:
                    continue
                db.execute("INSERT INTO queue(source,scope,item,version,path,hash,attributes,status) "
                           "VALUES (?,?,?,?,?,?,?,?)", (*row, "duplicate" if same_evidence else "pending"))
            inserted = db.total_changes - before
            db.execute("UPDATE source SET cursor=?, last_success=CASE WHEN ? THEN ? ELSE last_success END "
                       "WHERE name=? AND scope=?", (cursor, complete, int(time.time()), name, scope))
            return inserted

    def scan(self, name: str, scope: str) -> int:
        if name not in {"local", "pdf"}:
            raise ValueError("이 출처는 연결된 도구의 승인 범위 내보내기를 사용하세요.")
        base = PurePosixPath(scope)
        prefix = next((p for p in RAW if base.is_relative_to(p)), None)
        if prefix is None or str(base) != scope or ".." in base.parts:
            raise ValueError("허용된 raw 디렉터리를 지정하세요.")
        folder = self.root / base
        if not folder.is_dir() or any(p.is_symlink() for p in (folder, *folder.parents)
                                     if p != self.root and p.is_relative_to(self.root)):
            raise ValueError("실제 raw 디렉터리가 필요합니다.")
        with closing(self.connect()) as db:
            state = db.execute("SELECT * FROM source WHERE name=? AND scope=?", (name, scope)).fetchone()
            if state is None or not state["enabled"]:
                raise ValueError("운영자가 출처 범위를 먼저 활성화해야 합니다.")
            known = {row["item"]: (row["hash"], row["attributes"]) for row in db.execute(
                "SELECT item,hash,attributes FROM queue WHERE source=? AND scope=? ORDER BY id", (name, scope))}
        items = []
        suffixes = {".pdf"} if name == "pdf" else {".md", ".txt"}
        for path in sorted(folder.rglob("*")):
            if path.is_symlink() or not path.is_file() or path.suffix.lower() not in suffixes:
                continue
            relative = path.relative_to(self.root).as_posix()
            from wiki_managed_raw import metadata as managed_metadata
            current = fingerprint(raw_file(self.root, relative))
            managed = managed_metadata(self.root, relative, current, allow_incomplete=True)
            if managed is None:
                continue
            previous_hash, previous_metadata = known.get(relative, (None, "{}"))
            if (previous_hash != current or
                    (managed and not managed.items() <= json.loads(previous_metadata).items())):
                items.append(dict(id=relative, revision=current, path=relative))
            if len(items) == state["item_limit"]:
                break
        complete = len(items) < state["item_limit"]
        cursor = None if complete else uuid.uuid4().hex
        return self.receive(name, scope, items, state["cursor"], cursor, complete=complete)

    def claim(self, lease_seconds: int = 300) -> dict | None:
        now = int(time.time())
        with self.transaction() as db:
            db.execute("UPDATE queue SET status=CASE WHEN attempts>=3 THEN 'dead' ELSE 'retry' END,"
                       "lease=NULL,expires=NULL,error='처리 시간 만료' WHERE status='running' AND expires<=?", (now,))
            db.execute("UPDATE queue AS q SET status='superseded' WHERE status IN ('pending','retry','duplicate') "
                       "AND EXISTS (SELECT 1 FROM queue newer WHERE newer.source=q.source "
                       "AND newer.scope=q.scope AND newer.item=q.item AND newer.id>q.id)")
            row = db.execute(
                "SELECT q.* FROM queue q JOIN source s ON s.name=q.source AND s.scope=q.scope "
                "WHERE s.enabled AND q.status IN ('pending','retry','duplicate') AND q.available<=? "
                "AND NOT EXISTS (SELECT 1 FROM queue newer WHERE newer.source=q.source "
                "AND newer.scope=q.scope AND newer.item=q.item AND newer.id>q.id) ORDER BY q.id LIMIT 1", (now,),
            ).fetchone()
            if row is None:
                return None
            lease = uuid.uuid4().hex
            db.execute("UPDATE queue SET status='running',attempts=attempts+1,lease=?,expires=? WHERE id=?",
                       (lease, now + lease_seconds, row["id"]))
            return dict(row) | {"lease": lease, "attempts": row["attempts"] + 1}

    def finish(self, row: dict, *, candidate=None, error=None):
        attempts = row["attempts"]
        status = "proposed" if error is None else ("retry" if attempts < 3 else "dead")
        with self.transaction() as db:
            changed = db.execute(
                "UPDATE queue SET status=?,candidate=?,error=?,available=?,lease=NULL,expires=NULL "
                "WHERE id=? AND lease=? AND status='running'",
                (status, candidate, error, int(time.time()) + (60 * attempts if error else 0),
                 row["id"], row["lease"]),
            )
            if changed.rowcount != 1:
                raise ValueError("이 작업의 처리 임대가 종료됐습니다.")

    def retry(self, item: int):
        with self.transaction() as db:
            updated = db.execute("UPDATE queue SET status='pending',attempts=0,available=0,error=NULL "
                                 "WHERE id=? AND status IN ('retry','dead','duplicate')", (item,))
            if not updated.rowcount:
                raise ValueError("실패 대기열에서 재시도할 항목을 찾을 수 없습니다.")

    def propose(self, row: dict) -> dict:
        from wiki_store import Store

        path = raw_file(self.root, row["path"])
        if fingerprint(path) != row["hash"]:
            raise ValueError("원본이 변경됐습니다. 새 버전을 접수하세요.")
        attributes = json.loads(row["attributes"])
        from wiki_managed_raw import metadata as managed_metadata
        managed=managed_metadata(self.root,row["path"],row["hash"])
        if managed and any(attributes.get(k)!=v for k,v in managed.items()):
            raise ValueError("원본 배치의 매니페스트가 변경됐습니다. 다시 접수하세요.")
        check_scope(row["source"], row["scope"], row["path"], row["item"], row["version"],
                    row["hash"], attributes)
        attributes.pop("_validated_export", None)
        if path.suffix.lower() == ".pdf":
            start, end = attributes.get("page_start", 1), attributes.get("page_end", 10)
            tool = shutil.which("pdftotext")
            if tool:
                result = subprocess.run([tool, "-f", str(start), "-l", str(end), str(path), "-"],
                                        check=True, capture_output=True, timeout=30)
                content = result.stdout.decode("utf-8")
            else:
                try:
                    from pypdf import PdfReader
                except ImportError as error:
                    raise ValueError("PDF를 분석하려면 로컬 pdftotext 또는 pypdf가 필요합니다.") from error
                with path.open("rb") as stream:
                    reader = PdfReader(stream)
                    if reader.is_encrypted:
                        raise ValueError("암호화된 PDF는 운영자가 읽기 권한을 먼저 확인해야 합니다.")
                    content = "\n".join(page.extract_text() for page in reader.pages[start - 1:end])
        else:
            content = path.read_text(encoding="utf-8")
        title = next((line[2:].strip() for line in content.splitlines() if line.startswith("# ")), path.stem)
        tags = list(dict.fromkeys(re.findall(r"(?<![\w#])#([\w-]+)", content)))[:10]
        entities = list(dict.fromkeys(re.findall(r"\[\[([^\]|#]+)", content)))[:15]
        store = Store(self.root)
        prior = store.approved_documents()
        duplicate = [doc["id"] for doc in prior if doc["content"].strip() == content.strip()]
        related = [doc["id"] for doc in prior if set(entities) & set(doc["metadata"].get("entities", []))][:10]
        metadata = attributes | dict(extraction_limit=("pdf-page-preview" if path.suffix.lower() == ".pdf" else "text"),
                                     draft_truncated=len(content) > 24000,
                                     source_id=row["item"], source_revision=row["version"], source_type=row["source"],
                                     tags=tags, entities=entities, related_documents=related,
                                     duplicate_candidates=duplicate,
                                     recommendation="원본 제목, 태그, 위키 링크와 기존 승인 지식을 대조했습니다.")
        preset = ("llm_wiki_project" if (attributes.get("project")
                  or PurePosixPath(row["path"]).is_relative_to(RAW[1])) else "llm_wiki_knowledge")
        name = hashlib.sha256((row["source"] + "\0" + row["item"]).encode()).hexdigest()[:16]
        target = f"{preset}/wiki/{name}.md"
        if managed.get("aapf_kind"):
            from wiki_aapf import proposal_target
            target = proposal_target(managed)
            metadata["recommendation"] = (
                "검증된 AAPF 프로젝트 기록입니다. 프로젝트의 결정과 근거를 검토하세요."
                if managed["aapf_kind"] == "project"
                else "검증된 AAPF 지식 카드입니다. 공통 교훈과 적용 범위를 검토하세요."
            )
        draft = content[:24000]
        if not draft.strip():
            raise ValueError("추출한 텍스트가 없습니다.")
        if fingerprint(path) != row["hash"]:
            raise ValueError("분석 중 원본이 변경됐습니다.")
        return store.submit(row["path"], target, title, draft, metadata, intake_id=row["id"])

    def process(self, limit=20) -> dict:
        if not 1 <= limit <= 100:
            raise ValueError("실행당 1~100개 항목을 처리할 수 있습니다.")
        results = {"proposed": 0, "failed": 0}
        for _ in range(limit):
            row = self.claim()
            if row is None:
                break
            try:
                candidate = self.propose(row)
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                self.finish(row, error=type(error).__name__)
                results["failed"] += 1
            else:
                self.finish(row, candidate=candidate["id"])
                results["proposed"] += 1
        return results

    def state(self) -> dict:
        with closing(self.connect()) as db:
            scopes = [dict(row) for row in db.execute(
                "SELECT name,scope,enabled,item_limit,last_success FROM source ORDER BY name,scope")]
            counts = dict(db.execute("SELECT status,count(*) FROM queue GROUP BY status").fetchall())
            failed = [dict(row) for row in db.execute(
                "SELECT id,source,item,status,attempts,error FROM queue WHERE status IN ('retry','dead') ORDER BY id LIMIT 100")]
        return {"scopes": scopes, "counts": counts, "failed": failed}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vault", type=Path, default=Path.cwd())
    subs = parser.add_subparsers(dest="action", required=True)
    for name in ("enable", "disable", "scan", "receive"):
        command = subs.add_parser(name)
        command.add_argument("source", choices=sorted(SOURCES))
        command.add_argument("scope")
        if name in {"enable", "disable"}:
            command.add_argument("--limit", type=int, default=100)
    process = subs.add_parser("process")
    process.add_argument("--limit", type=int, default=20)
    subs.add_parser("status")
    retry = subs.add_parser("retry")
    retry.add_argument("item", type=int)
    args = parser.parse_args()
    try:
        intake = Intake(args.vault)
        if args.action in {"enable", "disable"}:
            intake.configure(args.source, args.scope, args.action == "enable", args.limit)
            result = intake.state()
        elif args.action == "scan":
            result = {"received": intake.scan(args.source, args.scope)}
        elif args.action == "receive":
            if (args.source not in {"local", "pdf"}
                    or not any(PurePosixPath(args.scope).is_relative_to(raw) for raw in RAW)):
                raise ValueError("출처 어댑터 wiki_sources.py 또는 로컬 raw 경로를 사용하세요.")
            page = json.load(sys.stdin)
            if type(page.get("complete")) is not bool:
                raise ValueError("페이지 완료 여부를 명시하세요.")
            result = {"received": intake.receive(args.source, args.scope, page["items"], page.get("previous"),
                                                  page.get("cursor"), complete=page["complete"])}
        elif args.action == "retry":
            intake.retry(args.item)
            result = intake.state()
        else:
            result = intake.process(args.limit) if args.action == "process" else intake.state()
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error) as error:
        print(f"수집 실패: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
