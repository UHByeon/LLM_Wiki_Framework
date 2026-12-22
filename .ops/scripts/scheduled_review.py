"""Framework의 고정 Git 리비전을 예약 점검하고 결과를 재사용한다."""

from __future__ import annotations

import argparse
from datetime import datetime, time, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from urllib.parse import unquote, urlsplit

from qa_journal import CHECKS, UNOBSERVED, GitJournal, JournalError, LocalJournal, git, git_text
from qa_review import inspect_references, instruction_metrics, missing_tree_entries


ROOT = Path(__file__).resolve().parents[2]
SEOUL = timezone(timedelta(hours=9), "Asia/Seoul")
PERIODS = {"daily": time(3), "weekly": time(9), "monthly": time(9, 20)}
LEASE = timedelta(minutes=20)
GRACE = timedelta(minutes=60)
LINK = re.compile(r"\]\(([^\n)]+)\)")
DOCS = ("AGENTS.md", "templates/vault/AGENTS.md")


def now():
    return datetime.now(timezone.utc)


def due(period: str, observed: datetime) -> datetime:
    local = observed.astimezone(SEOUL)
    day = local.date()
    if period == "weekly":
        day -= timedelta(days=day.weekday())
    elif period == "monthly":
        day = day.replace(day=1)
    slot = datetime.combine(day, PERIODS[period], SEOUL)
    if slot > local:
        previous = day - timedelta(days=7 if period == "weekly" else 1)
        if period == "monthly":
            previous = previous.replace(day=1)
        slot = datetime.combine(previous, PERIODS[period], SEOUL)
    return slot


def slot_key(period, slot, commit, tree):
    identity = f"framework-static-v1\n{period}\n{slot.isoformat()}\n{commit}\n{tree}"
    return f"runs/{slot.date()}/{period}/{hashlib.sha256(identity.encode()).hexdigest()}.json"


def scope_key(slot, commit, tree):
    identity = f"framework-static-v1\n{slot.date()}\n{commit}\n{tree}"
    return f"runs/{slot.date()}/shared/{hashlib.sha256(identity.encode()).hexdigest()}.json"


def assert_source(root, revision):
    if revision != "HEAD" and not re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", revision):
        raise JournalError("검사 리비전은 HEAD 또는 전체 커밋 식별자여야 합니다.")
    commit = git_text(root, "rev-parse", "--verify", f"{revision}^{{commit}}")
    tree = git_text(root, "rev-parse", f"{commit}^{{tree}}")
    return commit, tree


def archive(root, commit, target):
    with tempfile.TemporaryFile() as stream:
        subprocess.run(["git", "--no-optional-locks", "-C", str(root), "archive", "--format=tar", commit],
                       stdout=stream, stderr=subprocess.PIPE, check=True, timeout=90)
        stream.seek(0)
        with tarfile.open(fileobj=stream, mode="r|") as repo:
            for item in repo:
                path = PurePosixPath(item.name)
                if path.is_absolute() or ".." in path.parts or not (item.isdir() or item.isfile()):
                    raise JournalError("고정 트리에서 허용되지 않은 파일 유형이나 경로를 발견했습니다.")
                output = target.joinpath(*path.parts)
                if item.isdir():
                    output.mkdir(parents=True, exist_ok=True)
                else:
                    output.parent.mkdir(parents=True, exist_ok=True)
                    with repo.extractfile(item) as source, output.open("xb") as destination:
                        shutil.copyfileobj(source, destination)


def documentation(root):
    accounting = {}
    consistent = True
    for key, relative in zip(("framework", "vault_template"), DOCS):
        router = root / relative
        if not router.is_file():
            return False, accounting
        accounting[key] = instruction_metrics(router)
        consistent = consistent and not missing_tree_entries(router)
    for path in root.rglob("*.md"):
        if path.relative_to(root).parts[:2] == (".ops", "aapf"):
            continue
        for link in LINK.findall(path.read_text(encoding="utf-8")):
            if link.startswith("#"):
                continue
            parsed = urlsplit(link)
            if parsed.scheme or parsed.netloc:
                continue
            linked = (path.parent / unquote(parsed.path)).resolve()
            if not linked.is_relative_to(root) or not linked.exists():
                return False, accounting
    return consistent, accounting


def tests(directory):
    env = {name: os.environ[name] for name in ("PATH", "SYSTEMROOT", "TMP", "TMPDIR", "TEMP", "LANG", "LC_ALL")
           if name in os.environ}
    with tempfile.TemporaryDirectory(prefix="wiki-review-home-") as home:
        env.update(HOME=home, GIT_CONFIG_NOSYSTEM="1", PYTHONDONTWRITEBYTECODE="1",
                   HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
        try:
            result = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"],
                                    cwd=directory, env=env, capture_output=True, timeout=240, check=False)
        except subprocess.TimeoutExpired:
            return "timeout"
    return "passed" if result.returncode == 0 else "failed"


def inspect(root, commit, checkpoints, heartbeat):
    with tempfile.TemporaryDirectory(prefix="framework-qa-") as directory:
        target = Path(directory).resolve()
        archive(root, commit, target)
        if checkpoints.get("references") not in {"passed", "reused"}:
            _, mismatches = inspect_references(target)
            heartbeat("references", "failed" if mismatches else "passed")
        if checkpoints.get("instructions") not in {"passed", "reused"}:
            passed, metrics = documentation(target)
            heartbeat("instructions", "passed" if passed else "failed", metrics)
        if checkpoints.get("framework_tests") not in {"passed", "reused"}:
            heartbeat("framework_tests", tests(target))
        if checkpoints.get("starter_tests") not in {"passed", "reused"}:
            starter = target / "templates/vault"
            heartbeat("starter_tests", tests(starter) if (starter / "tests").is_dir() else "failed")


def leased(record, instant):
    return record and record["status"] == "running" and datetime.fromisoformat(record["expires_at"]) > instant


def new_record(period, slot, commit, tree, instant, environment):
    return {"run_id": os.urandom(16).hex(), "project_id": "llm-wiki-framework", "task_id": "framework-static-v1",
            "schedule_type": period, "scheduled_at": slot.isoformat(), "started_at": instant.isoformat(),
            "completed_at": None, "heartbeat_at": instant.isoformat(), "expires_at": (instant + LEASE).isoformat(),
            "execution_environment": environment, "source_commit": commit, "source_tree": tree,
            "checked_scope": [], "unchecked_scope": sorted(CHECKS | UNOBSERVED), "status": "running", "error": None,
            "result_commit": None, "next_action": "리스가 만료되거나 실행이 완료될 때까지 기다린다.", "attempt": 1,
            "checks": {}, "instruction_metrics": {}}


def reusable(records, record):
    eligible = [row for row in records if row and row["status"] == "completed"
                and row["source_commit"] == record["source_commit"] and row["source_tree"] == record["source_tree"]
                and row["task_id"] == record["task_id"] and set(row["checked_scope"]) == CHECKS]
    return max(eligible, key=lambda row: row["completed_at"], default=None)


def add_weekly_delta(record, journal):
    if record["schedule_type"] != "weekly":
        return
    rows = [row for row in journal.records() if row and row["schedule_type"] == "weekly" and row["status"] == "completed"
            and row["scheduled_at"] < record["scheduled_at"]]
    earlier = max(rows, key=lambda row: row["scheduled_at"], default=None)
    prior = earlier["instruction_metrics"] if earlier else {}
    for key, metrics in record["instruction_metrics"].items():
        metrics["line_delta"] = metrics["lines"] - prior[key]["lines"] if key in prior else None


def execute(journal, root, period, slot, commit, tree, environment, *, clock=now, checks=inspect):
    instant = clock()
    key = slot_key(period, slot, commit, tree)
    candidate = new_record(period, slot, commit, tree, instant, environment)

    def acquire(previous):
        if previous and (previous["status"] == "completed" or leased(previous, clock())):
            return previous
        if previous:
            if previous["attempt"] >= 100:
                raise JournalError("같은 회차의 재시도 횟수를 초과했습니다.")
            return dict(candidate, attempt=previous["attempt"] + 1, checks=previous["checks"],
                        instruction_metrics=previous["instruction_metrics"])
        return candidate

    record, revision = journal.update(key, acquire)
    if record["run_id"] != candidate["run_id"]:
        outcome = "reused" if record["status"] == "completed" else "running"
        return dict(record, result_commit=revision, disposition=outcome)

    def save():
        def guarded(previous):
            if not previous or previous["run_id"] != record["run_id"] or not leased(previous, clock()):
                raise JournalError("점검 리스가 만료되었거나 다른 실행에 넘어갔습니다.")
            return record
        return journal.update(key, guarded)

    def heartbeat(name, status, metrics=None):
        record["checks"][name] = status
        if metrics is not None:
            record["instruction_metrics"] = metrics
        instant = clock()
        record.update(heartbeat_at=instant.isoformat(), expires_at=(instant + LEASE).isoformat(),
                      checked_scope=sorted(record["checks"]),
                      unchecked_scope=sorted((CHECKS - record["checks"].keys()) | UNOBSERVED))
        save()

    shared = scope_key(slot, commit, tree)
    scope, _ = journal.update(shared, acquire)
    scope_owner = scope["run_id"] == record["run_id"]
    if not scope_owner and scope["status"] != "completed":
        record["status"] = "waiting"
        record, revision = save()
        return dict(record, result_commit=revision, disposition="waiting_same_day")

    prior = None
    try:
        prior = reusable(journal.records(slot.date()), record) if scope_owner else scope
        if prior:
            for name in sorted(CHECKS):
                heartbeat(name, "reused", prior["instruction_metrics"] if name == "instructions" else None)
        else:
            checks(root, commit, record["checks"], heartbeat)
        failure = None if (set(record["checks"]) == CHECKS and all(
            status in {"passed", "reused"} for status in record["checks"].values())) else "check_failed"
    except (OSError, ValueError, subprocess.SubprocessError, tarfile.TarError):
        failure = "internal_failure"
    add_weekly_delta(record, journal)
    record.update(status="failed" if failure else "completed", error=failure, completed_at=clock().isoformat(),
                  next_action="실패 항목을 다시 검사한다." if failure else "미검사 항목을 허용된 환경에서 확인한다.")
    if scope_owner:
        def release_scope(previous):
            if not previous or previous["run_id"] != record["run_id"] or not leased(previous, clock()):
                raise JournalError("공유 검사 범위의 리스가 만료되었습니다.")
            return record
        journal.update(shared, release_scope)
    record, revision = save()
    return dict(record, result_commit=revision, disposition="cross_period_reuse" if prior else "executed")


def reconcile(root, remote=False):
    local, local_tree = assert_source(root, "HEAD")
    git_status = git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all").stdout
    changes = [row for row in git_status.decode(errors="replace").split("\0") if row]
    observed = "cached"
    candidate = git_text(root, "rev-parse", "--verify", "refs/remotes/origin/main", check=False)
    if remote:
        GitJournal(root)
        candidate, _ = git_text(root, "ls-remote", "origin", "HEAD").split()
        observed = "remote"
    result = dict(local_commit=local, local_tree=local_tree, remote_commit=candidate or None,
                  remote_observation=observed, dirty=bool(changes), worktree_changes=changes)
    if not candidate or git(root, "cat-file", "-e", f"{candidate}^{{commit}}", check=False).returncode:
        return dict(result, relationship="unverified", next_action="원격 커밋 확보 후 실제 파일을 대조한다.")
    remote_tree = git_text(root, "rev-parse", f"{candidate}^{{tree}}")
    if candidate == local:
        relationship = "identical_revision"
    elif git(root, "merge-base", "--is-ancestor", candidate, local, check=False).returncode == 0:
        relationship = "local_ahead"
    elif git(root, "merge-base", "--is-ancestor", local, candidate, check=False).returncode == 0:
        relationship = "remote_ahead"
    else:
        relationship = "diverged"
    file_changes = git_text(root, "diff", "--name-status", "-M", candidate, local, "--").splitlines()
    common = git_text(root, "merge-base", candidate, local, check=False)
    return dict(result, remote_tree=remote_tree, common_commit=common or None, revision_changes=file_changes,
                relationship=relationship, tree_matches=local_tree == remote_tree,
                next_action="작업 파일의 변경·삭제·이동을 검토한다." if changes or file_changes else "동일 검사 범위를 재사용한다.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("period", nargs="?", choices=PERIODS)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--history", action="store_true")
    mode.add_argument("--reconcile", action="store_true")
    mode.add_argument("--dry-run", action="store_true", help="고정 트리 검사를 수행하며 이력을 저장하지 않는다.")
    parser.add_argument("--publish", action="store_true", help="Framework 공개 결과 브랜치를 사용한다.")
    parser.add_argument("--cloud", action="store_true")
    parser.add_argument("--revision", default="HEAD")
    parser.add_argument("--scheduled-at", help="유효한 회차의 시간대 포함 시각")
    args = parser.parse_args()
    if not (args.history or args.reconcile or args.period):
        parser.error("예약 종류를 지정하십시오.")
    try:
        if args.reconcile:
            result = reconcile(ROOT, args.publish)
            if args.publish:
                journal = GitJournal(ROOT)
                rows = journal.records(include_commits=True)
                result["recent_public_runs"] = sorted(rows, key=lambda row: row["scheduled_at"], reverse=True)[:12]
                result["recent_cloud_observations"] = journal.cloud_observations()[:12]
        elif args.history:
            journal = GitJournal(ROOT) if args.publish else LocalJournal(ROOT / ".wiki-runtime")
            rows = journal.records(include_commits=True) if args.publish else journal.records()
            result = {"records": rows}
            if args.publish:
                result["cloud_observations"] = journal.cloud_observations()
        else:
            commit, tree = assert_source(ROOT, args.revision)
            slot = due(args.period, now())
            if args.scheduled_at:
                requested = datetime.fromisoformat(args.scheduled_at)
                if requested.tzinfo is None or requested != due(args.period, requested):
                    raise JournalError("예약 회차는 정해진 실행 시각과 일치해야 합니다.")
                slot = requested.astimezone(SEOUL)
            hosted = (os.environ.get("GITHUB_ACTIONS") == "true" and
                      os.environ.get("GITHUB_REPOSITORY") == "UHByeon/LLM_Wiki_Framework" and
                      os.environ.get("GITHUB_SHA") == commit)
            if args.cloud and args.publish and not hosted:
                raise JournalError("클라우드 게시에는 Framework Actions의 고정 리비전이 필요합니다.")
            environment = "github-actions" if hosted else "local"
            if args.cloud and not args.dry_run and now() < slot + GRACE:
                result = dict(status="grace", scheduled_at=slot.isoformat(), next_action="로컬 실행 유예 시간을 기다린다.")
            elif args.dry_run:
                checks = {}
                report = {}
                def preview(name, status, metrics=None):
                    checks[name] = status
                    if metrics is not None:
                        report.update(metrics)
                inspect(ROOT, commit, checks, preview)
                result = dict(status="completed" if set(checks.values()) == {"passed"} else "failed", mode="preview",
                              source_commit=commit, source_tree=tree, checks=checks, instruction_metrics=report,
                              unchecked_scope=sorted(UNOBSERVED))
            else:
                journal = GitJournal(ROOT) if args.publish else LocalJournal(ROOT / ".wiki-runtime")
                if args.publish:
                    journal.verify_source(commit)
                result = execute(journal, ROOT, args.period, slot, commit, tree, environment)
                if args.publish and not args.cloud:
                    local = LocalJournal(ROOT / ".wiki-runtime")
                    local.update(slot_key(args.period, slot, commit, tree), lambda _: result)
            if not args.cloud and not args.publish:
                result["working_tree_dirty"] = bool(git_text(ROOT, "status", "--porcelain", "--untracked-files=all"))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if result.get("status") == "failed" else 0
    except JournalError as error:
        print(json.dumps({"status": "blocked", "error": str(error)}, ensure_ascii=False))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, tarfile.TarError) as error:
        print(json.dumps({"status": "blocked", "error": type(error).__name__}, ensure_ascii=False))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
