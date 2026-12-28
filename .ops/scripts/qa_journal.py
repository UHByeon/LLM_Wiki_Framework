"""예약 판정 기록과 단일 결과 브랜치의 비교 후 갱신."""

from __future__ import annotations

import json
from datetime import datetime
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import tempfile
from contextlib import closing


REF = "refs/heads/automation/framework-reviews"
OID = re.compile(r"[a-f0-9]{40}(?:[a-f0-9]{24})?")
PUBLIC_URL = re.compile(
    r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
    r"UHByeon/LLM_Wiki_Framework(?:\.git)?/?", re.I
)
METRICS = {"headings", "blank", "tree", "references", "instructions", "detail", "duplicate",
           "examples", "lines", "bytes", "tokens", "navigation_fraction", "line_delta", "recommendation"}
ASSESSMENTS = {"현재 구조 유지 권장", "상세 내용 분리 권장", "일부 경량화 권장", "구조 재정비 필요"}
CHECKS = {"references", "instructions", "framework_tests", "starter_tests"}
UNOBSERVED = {"live_connectors", "semantic_review", "native_automation", "device_search", "private_vault"}
NEXT = {"계획된 다음 회차를 기다린다.", "미검사 항목을 허용된 환경에서 확인한다.",
        "실패 항목을 다시 검사한다.", "리스가 만료되거나 실행이 완료될 때까지 기다린다."}
DATE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:[+-]\d{2}:\d{2}|Z)")
KEY = re.compile(r"runs/\d{4}-\d{2}-\d{2}/(?:daily|weekly|monthly|shared)/[a-f0-9]{64}\.json")
CLOUD_KEY = re.compile(r"cloud-observations/(\d{4}-\d{2}-\d{2})/(daily|weekly|monthly|trial)/([a-f0-9]{40}(?:[a-f0-9]{24})?)\.json")


class JournalError(RuntimeError):
    pass


def git(root: Path, *args, data=None, env=None, check=True, timeout=25):
    return subprocess.run(
        ["git", "--no-optional-locks", "-C", str(root), *args],
        input=data, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=timeout, check=check,
    )


def git_text(root: Path, *args, **kwargs):
    return git(root, *args, **kwargs).stdout.decode("utf-8", errors="replace").strip()


def public_record(record: dict) -> dict:
    """고정 필드만 복사하고 경로·오류 원문·로컬 환경 정보의 전송을 막는다."""
    validator = {
        "run_id": lambda x: re.fullmatch(r"[a-f0-9]{32}", x),
        "project_id": lambda x: x == "llm-wiki-framework",
        "task_id": lambda x: x == "framework-static-v1",
        "schedule_type": lambda x: x in {"daily", "weekly", "monthly"},
        "scheduled_at": lambda x: bool(DATE.fullmatch(x)),
        "started_at": lambda x: bool(DATE.fullmatch(x)),
        "completed_at": lambda x: x is None or bool(DATE.fullmatch(x)),
        "heartbeat_at": lambda x: bool(DATE.fullmatch(x)),
        "expires_at": lambda x: bool(DATE.fullmatch(x)),
        "execution_environment": lambda x: x in {"local", "github-actions"},
        "source_commit": lambda x: bool(OID.fullmatch(x)),
        "source_tree": lambda x: bool(OID.fullmatch(x)),
        "checked_scope": lambda x: isinstance(x, list) and set(x) <= CHECKS,
        "unchecked_scope": lambda x: isinstance(x, list) and set(x) <= CHECKS | UNOBSERVED,
        "status": lambda x: x in {"running", "completed", "failed", "waiting"},
        "error": lambda x: x in {None, "check_failed", "internal_failure"},
        "result_commit": lambda x: x is None,
        "next_action": lambda x: x in NEXT,
        "attempt": lambda x: type(x) is int and 1 <= x <= 100,
    }
    try:
        result = {key: record[key] for key, valid in validator.items() if valid(record[key])}
        if set(result) != set(validator):
            raise ValueError
        checks = record.get("checks", {})
        if any(k not in CHECKS or v not in {"passed", "failed", "timeout", "reused"} for k, v in checks.items()):
            raise ValueError
        result["checks"] = checks
        metrics = record.get("instruction_metrics", {})
        result["instruction_metrics"] = {
            k: {field: value for field, value in row.items() if field in METRICS and (
                value is None or type(value) in {int, float} or field == "recommendation" and value in ASSESSMENTS
            )}
            for k, row in metrics.items() if k in {"framework", "vault_template"}
        }
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise JournalError("공개 결과의 허용 형식을 확인할 수 없습니다.") from exc
    return result


class LocalJournal:
    def __init__(self, runtime: Path):
        if runtime.is_symlink():
            raise JournalError("예약 상태 경로는 심볼릭 링크일 수 없습니다.")
        self.path = runtime / "framework-reviews.sqlite3"
        if self.path.is_symlink():
            raise JournalError("예약 이력 파일은 심볼릭 링크일 수 없습니다.")

    def connect(self):
        self.path.parent.mkdir(mode=0o700, exist_ok=True)
        try:
            descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            if not self.path.is_file() or self.path.is_symlink():
                raise JournalError("예약 이력 경로는 일반 파일이어야 합니다.")
        else:
            os.close(descriptor)
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("CREATE TABLE IF NOT EXISTS runs (key TEXT PRIMARY KEY, record TEXT NOT NULL)")
        return db

    def update(self, key, transform):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT record FROM runs WHERE key = ?", (key,)).fetchone()
            previous = json.loads(row[0]) if row else None
            record = transform(previous)
            if record is not None and record != previous:
                db.execute("INSERT INTO runs VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET record=excluded.record",
                           (key, json.dumps(record, ensure_ascii=False)))
            return record, None

    def records(self, day=None):
        if not self.path.exists():
            return []
        with closing(sqlite3.connect(f"{self.path.resolve().as_uri()}?mode=ro", uri=True, timeout=10)) as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='runs'").fetchone():
                return []
            if day is None:
                rows = db.execute("SELECT record FROM runs WHERE key NOT LIKE '%/shared/%' ORDER BY key DESC LIMIT 300").fetchall()
            else:
                rows = db.execute("SELECT record FROM runs WHERE key LIKE ? AND key NOT LIKE '%/shared/%'",
                                  (f"runs/{day}/%",)).fetchall()
        return [json.loads(row[0]) for row in rows]


class GitJournal:
    def __init__(self, root: Path, *, verify_origin=True):
        self.root = root
        if verify_origin:
            urls = [git_text(root, "remote", "get-url", *flags, "origin").splitlines()
                    for flags in (("--all",), ("--push", "--all"))]
            if any(len(value) != 1 or not PUBLIC_URL.fullmatch(value[0]) for value in urls):
                raise JournalError("Framework 공개 origin을 확인할 수 없습니다.")

    def verify_source(self, commit):
        refs = git_text(self.root, "ls-remote", "origin", "HEAD", "refs/heads/release/*")
        for line in refs.splitlines():
            origin_commit, ref = line.split()
            if not OID.fullmatch(origin_commit):
                continue
            if origin_commit == commit:
                return
            if ref == "HEAD" and git(self.root, "merge-base", "--is-ancestor", commit, origin_commit, check=False).returncode == 0:
                return
        raise JournalError("이미 공개된 기본 브랜치나 릴리스 브랜치의 리비전만 결과를 게시할 수 있습니다.")

    def head(self):
        output = git_text(self.root, "ls-remote", "--heads", "origin", REF)
        if not output:
            return None
        commit, ref = output.split()
        if ref != REF or not OID.fullmatch(commit):
            raise JournalError("결과 브랜치 식별자가 올바르지 않습니다.")
        if git(self.root, "cat-file", "-e", f"{commit}^{{commit}}", check=False).returncode:
            git(self.root, "fetch", "--no-tags", "--no-write-fetch-head", "origin", commit)
        return commit

    def read(self, head, key):
        if head is None:
            return None
        output = git(self.root, "cat-file", "blob", f"{head}:{key}", check=False)
        if output.returncode:
            return None
        if len(output.stdout) > 32768:
            raise JournalError("공개 점검 기록이 허용 크기를 초과합니다.")
        return public_record(json.loads(output.stdout))

    def records(self, day=None, *, include_commits=False):
        head = self.head()
        if head is None:
            return []
        args = ["ls-tree", "-rz", "--name-only", head, "--", f"runs/{day}/" if day else "runs/"]
        paths = git(self.root, *args).stdout.decode().split("\0")
        supported = [key for key in sorted(paths, reverse=True) if KEY.fullmatch(key) and "/shared/" not in key]
        results = []
        for key in supported[:300]:
            record = self.read(head, key)
            if record:
                if include_commits:
                    record["result_commit"] = git_text(self.root, "log", "-1", "--format=%H", head, "--", key)
                results.append(record)
        return results

    def cloud_observations(self):
        head = self.head()
        if head is None:
            return []
        paths = git(self.root, "ls-tree", "-rz", "--name-only", head, "--", "cloud-observations/").stdout.decode().split("\0")
        results = []
        for key in sorted(paths, reverse=True):
            match = CLOUD_KEY.fullmatch(key)
            if not match:
                continue
            day, period, source = match.groups()
            content = git(self.root, "cat-file", "blob", f"{head}:{key}", check=False).stdout
            if len(content) > 32768:
                continue
            try:
                record = json.loads(content)
                completed, scheduled = record["completed_at"], record["scheduled_at"]
                checked, unchecked = record["checked_scope"], record["unchecked_scope"]
                tree = record["source_tree"]
                if (record["source_commit"] != source or record["schedule_type"] != period
                        or record["execution_environment"] != "chatgpt-cloud"
                        or record["status"] not in ("completed", "failed")
                        or not DATE.fullmatch(completed) or not DATE.fullmatch(scheduled)
                        or not scheduled.startswith(day) or not OID.fullmatch(tree)
                        or not isinstance(checked, dict) or set(checked) != CHECKS
                        or any(value not in ("passed", "failed", "timeout") for value in checked.values())
                        or record["status"] == "completed" and set(checked.values()) != {"passed"}
                        or not isinstance(unchecked, list) or not set(unchecked) <= UNOBSERVED):
                    continue
                datetime.fromisoformat(completed.replace("Z", "+00:00"))
                datetime.fromisoformat(scheduled.replace("Z", "+00:00"))
            except (ValueError, TypeError, KeyError):
                continue
            allowed = ("source_commit", "source_tree", "schedule_type", "execution_environment", "status",
                       "scheduled_at", "completed_at", "checked_scope", "unchecked_scope")
            result = {field: record[field] for field in allowed}
            result["project_id"] = "llm-wiki-framework"
            result["result_commit"] = git_text(self.root, "log", "-1", "--format=%H", head, "--", key)
            results.append(result)
            if len(results) == 40:
                break
        return results

    def update(self, key, transform):
        if not KEY.fullmatch(key):
            raise JournalError("예약 기록 경로가 올바르지 않습니다.")
        for _ in range(5):
            head = self.head()
            previous = self.read(head, key)
            record = transform(previous)
            if record is None or record == previous:
                revision = git_text(self.root, "log", "-1", "--format=%H", head, "--", key) if head and record else None
                return record, revision
            record = public_record(record)
            candidate = self.commit(head, key, record)
            output = git(self.root, "push", "--porcelain", "origin", f"{candidate}:{REF}", check=False)
            observed = self.head()
            if observed and git(self.root, "merge-base", "--is-ancestor", candidate, observed, check=False).returncode == 0:
                return record, candidate
            if output.returncode and observed == head:
                raise JournalError("공개 점검 기록을 푸시하지 못했습니다.")
        raise JournalError("결과 브랜치가 계속 변경되었습니다. 원격 이력을 다시 확인해야 합니다.")

    def commit(self, head, key, record):
        content = (json.dumps(record, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode()
        blob = git_text(self.root, "hash-object", "-w", "--stdin", data=content)
        with tempfile.TemporaryDirectory(prefix="wiki-review-index-") as directory:
            env = {**os.environ, "GIT_INDEX_FILE": str(Path(directory) / "index")}
            git(self.root, "read-tree", *([head] if head else ["--empty"]), env=env)
            git(self.root, "update-index", "--add", "--cacheinfo", f"100644,{blob},{key}", env=env)
            tree = git_text(self.root, "write-tree", env=env)
        identity = ["-c", "user.name=Framework Review", "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
                    "-c", "commit.gpgSign=false"]
        return git_text(self.root, *identity, "commit-tree", tree, *(["-p", head] if head else []),
                        "-m", "Framework 정적 점검 기록")
