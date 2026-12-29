"""기존 Vault에 프레임워크 파일 업데이트를 계획하거나 적용한다."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from uuid import uuid4


FRAMEWORK = Path(__file__).resolve().parents[2]
TEMPLATE = "templates/vault"
STRUCTURE = "system/vault-structure-version.txt"
VERSION = "system/wiki-version.txt"
JOURNALS = ".wiki-runtime/vault-updates"
MANAGED = frozenset({
    ".gitignore", "AGENTS.md", "CLAUDE.md", "README.md",
    "bootstrap/FIRST_RUN.md", "bootstrap/MAC_SETUP.md", "bootstrap/VERIFY_ORCA.md",
    "bootstrap/WIKI_LIAISON.md", "bootstrap/WIKI_QA.md",
    "system/aapf-wiki-handoff.md", "system/approval.md", "system/coverage.md", "system/cross-project-wiki.md",
    "system/github-sync.md", "system/index.md", "system/layout.md", "system/logging.md", "system/project-records.md",
    "system/project-roles.md", "system/review-inputs.md", "system/releases/1.2.0-rc.2.md",
    "system/setup.md", "system/weekly-review.md",
    "system/wiki-release.md", VERSION, "system/수집 목적 템플릿.md", "system/자료 인제스트.md",
    "system/templates/project-index.md", "system/templates/project-record.md",
    "system/templates/project-structure.md", "system/templates/raw-batch-manifest.json",
    "system/templates/wiki-request.md",
    "system/tools/check-raw-intake.py", "system/tools/doctor.py", "system/tools/search_setup.py",
    "system/tools/wiki_benchmark.py", "system/tools/wiki_candidate.py", "system/tools/wiki_dashboard.py",
    "system/tools/wiki_intake.py", "system/tools/wiki_operations.py", "system/tools/wiki_profile.py",
    "system/tools/wiki_review.py", "system/tools/wiki_search.py", "system/tools/wiki_sources.py",
    "system/tools/wiki_store.py", "system/tools/wiki_aapf.py", "tests/test_aapf_intake.py",
    "system/tools/dashboard/dashboard.css", "system/tools/dashboard/dashboard.js",
    "system/tools/dashboard/index.html",
    "system/personal-rawstore.md", "system/releases/1.3.0-rc.1.md",
    "system/personal-backup.md", "system/releases/1.3.1-rc.1.md", "system/tools/wiki_backup.py", "tests/test_personal_backup.py",
    "system/tools/wiki_local.py", "system/tools/wiki_pdf.py", "system/tools/wiki_rawstore.py",
    "system/tools/wiki_personal.py", "system/tools/wiki_managed_raw.py", "tests/test_personal_rawstore.py",
    "tests/test_operations.py", "tests/test_profile.py", "tests/test_review.py",
    "tests/test_search.py", "tests/test_sources.py", "tests/test_store.py",
} | {
    f".{tool}/skills/wiki-{skill}/SKILL.md"
    for tool in ("agents", "claude") for skill in ("ingest", "lint", "query")
})


class UpdateError(ValueError):
    """업데이트의 경로 또는 기록을 검증하지 못했다."""


def digest(data):
    return sha256(data).hexdigest() if data is not None else None


def git(framework, *args):
    environment = {key: value for key, value in os.environ.items()
                   if key not in {"GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE"}}
    return subprocess.check_output(
        ["git", "-C", str(framework), *args], stderr=subprocess.PIPE, env=environment
    )


@contextmanager
def parent(root, relative, *, create=False):
    segments = relative.split("/")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    descriptor = os.open(root, flags)
    try:
        for name in segments[:-1]:
            try:
                child = os.open(name, flags, dir_fd=descriptor)
            except FileNotFoundError:
                if not create:
                    raise
                try:
                    os.mkdir(name, mode=0o700, dir_fd=descriptor)
                    os.fsync(descriptor)
                except FileExistsError:
                    pass
                child = os.open(name, flags, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
        yield descriptor, segments[-1]
    finally:
        os.close(descriptor)


def read_at(directory, name):
    try:
        descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    except FileNotFoundError:
        return None, None
    before = os.fstat(descriptor)
    if not stat.S_ISREG(before.st_mode):
        os.close(descriptor)
        raise UpdateError("일반 파일이 아닌 경로는 변경할 수 없습니다.")
    with os.fdopen(descriptor, "rb") as file:
        data = file.read()
        after = os.stat(name, dir_fd=directory, follow_symlinks=False)
        if (
            not os.path.samestat(before, after)
            or before.st_mtime_ns != after.st_mtime_ns
            or before.st_ctime_ns != after.st_ctime_ns
        ):
            raise UpdateError("검사 중 파일이 변경됐습니다.")
    return data, stat.S_IMODE(before.st_mode) & 0o777


def read(root, relative):
    try:
        with parent(root, relative) as (directory, name):
            return read_at(directory, name)
    except FileNotFoundError:
        return None, None


def target_root(vault, framework):
    if os.name != "posix" or not hasattr(os, "O_NOFOLLOW"):
        raise UpdateError("안전한 경로 검사를 지원하는 POSIX 환경이 필요합니다.")
    if Path(vault).is_symlink():
        raise UpdateError("심볼릭 링크 대신 실제 Vault 경로를 사용하세요.")
    root = Path(vault).resolve(strict=True)
    if root.is_relative_to(framework):
        raise UpdateError("프레임워크 저장소 내부는 기존 Vault 업데이트 대상이 될 수 없습니다.")
    marker = read(root, STRUCTURE)[0]
    ignores = read(root, ".gitignore")[0]
    if not marker or not ignores or b".wiki-runtime/" not in ignores.splitlines():
        raise UpdateError("Vault 구조 버전과 로컬 백업 경로의 Git 제외 규칙을 확인하세요.")
    runtime = root / ".wiki-runtime"
    if runtime.exists() or runtime.is_symlink():
        info = runtime.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o022:
            raise UpdateError("로컬 백업 폴더의 소유자와 접근 권한을 확인하세요.")
    for domain in ("llm_wiki_knowledge", "llm_wiki_project"):
        for area in ("raw", "wiki", "project"):
            with parent(root, f"{domain}/{area}/marker"):
                pass
    return root, marker.strip()


def baseline(framework, ref):
    if Path(git(framework, "rev-parse", "--show-toplevel").decode().strip()).resolve() != framework:
        raise UpdateError("업데이트 도구의 프레임워크 Git 루트를 확인하세요.")
    commit = git(framework, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}").decode().strip()
    files = {}
    for record in git(framework, "ls-tree", "-r", "-z", "--full-tree", commit, "--", TEMPLATE).split(b"\0"):
        if not record:
            continue
        info, absolute = record.split(b"\t", 1)
        mode, kind, object_id = info.decode().split()
        relative = absolute.decode().removeprefix(TEMPLATE + "/")
        if relative in MANAGED | {STRUCTURE}:
            if mode not in {"100644", "100755"} or kind != "blob":
                raise UpdateError(f"기준 배포본에 일반 파일이 아닌 경로가 있습니다. {relative}")
            files[relative] = git(framework, "cat-file", "blob", object_id)
    return commit, files


def preparation(vault, ref, framework):
    root, structure = target_root(vault, framework)
    commit, prior = baseline(framework, ref)
    template = framework / TEMPLATE
    current_structure = read(template, STRUCTURE)[0]
    template_ignore = read(template, ".gitignore")[0]
    if not template_ignore or b".wiki-runtime/" not in template_ignore.splitlines():
        raise UpdateError("배포 템플릿의 로컬 백업 경로 제외 규칙을 확인하세요.")
    if not current_structure or prior.get(STRUCTURE, b"").strip() != current_structure.strip():
        raise UpdateError("구조 버전이 다른 배포본에는 별도 이전 절차가 필요합니다.")
    if structure != current_structure.strip():
        raise UpdateError("Vault 구조 버전이 배포 템플릿과 일치하지 않습니다.")

    changes = []
    prepared = []
    for relative in sorted(MANAGED, key=lambda path: (path == VERSION, path)):
        previous = prior.get(relative)
        release, release_mode = read(template, relative)
        if previous == release:
            continue
        outcome = {"path": relative, "before_hash": digest(previous), "release_hash": digest(release)}
        changes.append(outcome)
        if release is None:
            outcome["status"] = "retained"
            continue
        try:
            live, live_mode = read(root, relative)
        except (OSError, UpdateError):
            outcome["status"] = "unsafe"
            continue
        if live == release:
            outcome["status"] = "current"
        elif live == previous:
            outcome["status"] = "ready"
            prepared.append((outcome, live, live_mode, release, release_mode))
        else:
            outcome["status"] = "customized"
    if any(row["status"] in {"unsafe", "customized"} for row in changes):
        for item in prepared.copy():
            if item[0]["path"] == VERSION:
                item[0]["status"] = "retained"
                prepared.remove(item)
    return root, commit, changes, prepared


@contextmanager
def journal_lock(root):
    import fcntl

    with parent(root, f"{JOURNALS}/lock", create=True) as (directory, name):
        info = os.fstat(directory)
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise UpdateError("업데이트 기록 폴더의 소유자와 접근 권한을 확인하세요.")
        fd = os.open(name, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=directory)
        try:
            lock = os.fstat(fd)
            if not stat.S_ISREG(lock.st_mode) or lock.st_uid != os.geteuid() or lock.st_nlink != 1:
                raise UpdateError("업데이트 잠금 경로가 올바르지 않습니다.")
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)


def replace(root, relative, expected, data, mode, journal):
    """현재 해시를 확인한 뒤 한 파일을 원자적으로 교체한다."""
    with parent(root, relative, create=data is not None) as (directory, name):
        if digest(read_at(directory, name)[0]) != expected:
            raise UpdateError("현재 파일이 계획 시점의 해시와 다릅니다.")
        if data is None:
            os.unlink(name, dir_fd=directory)
            os.fsync(directory)
            return
        with parent(root, f"{journal}/temp") as (staging, _):
            temporary = f".staged-{uuid4().hex}"
            fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=staging)
            try:
                with os.fdopen(fd, "wb") as file:
                    file.write(data)
                    file.flush()
                    os.fchmod(file.fileno(), mode)
                    os.fsync(file.fileno())
                with parent(root, relative) as (current, _):
                    if not os.path.samestat(os.fstat(directory), os.fstat(current)):
                        raise UpdateError("현재 파일의 상위 폴더가 변경됐습니다.")
                if digest(read_at(directory, name)[0]) != expected:
                    raise UpdateError("현재 파일이 계획 시점의 해시와 다릅니다.")
                if expected is None:
                    os.link(temporary, name, src_dir_fd=staging, dst_dir_fd=directory, follow_symlinks=False)
                else:
                    os.replace(temporary, name, src_dir_fd=staging, dst_dir_fd=directory)
                os.fsync(directory)
            finally:
                try:
                    os.unlink(temporary, dir_fd=staging)
                except FileNotFoundError:
                    pass
                os.fsync(staging)


def update(vault: Path, ref: str, *, apply=False, framework: Path = FRAMEWORK):
    framework = framework.resolve()
    root, commit, changes, prepared = preparation(vault, ref, framework)
    result = {"mode": "apply" if apply else "preview", "from_commit": commit, "changes": changes}
    if not apply or not prepared:
        return result
    with journal_lock(root):
        update_id = uuid4().hex
        journal = f"{JOURNALS}/{update_id}"
        with parent(root, f"{journal}/manifest.json", create=True):
            pass
        operations = []
        for outcome, before, before_mode, _release, _release_mode in prepared:
            record = {key: outcome[key] for key in ("path", "before_hash", "release_hash")}
            record["before_mode"] = before_mode
            operations.append(record)
            if before is not None:
                replace(root, f"{journal}/before/{outcome['path']}", None, before, 0o600, journal)
        manifest = {"schema": 1, "id": update_id, "from_commit": commit, "operations": operations}
        replace(root, f"{journal}/manifest.json", None, json.dumps(manifest).encode(), 0o600, journal)
        result["update_id"] = update_id
        conflict = False
        for outcome, _before, before_mode, release, release_mode in prepared:
            relative = outcome["path"]
            if relative == VERSION and conflict:
                outcome["status"] = "retained"
                continue
            try:
                mode = before_mode if before_mode is not None else release_mode
                replace(root, relative, outcome["before_hash"], release, mode, journal)
            except (OSError, UpdateError):
                outcome["status"] = "conflict"
                conflict = True
            else:
                outcome["status"] = "applied"
    return result


def rollback(vault: Path, update_id: str, *, apply=False, framework: Path = FRAMEWORK):
    root, _structure = target_root(vault, framework.resolve())
    if not re.fullmatch(r"[0-9a-f]{32}", update_id):
        raise UpdateError("업데이트 기록의 식별자를 입력하세요.")
    journal = f"{JOURNALS}/{update_id}"
    payload = read(root, f"{journal}/manifest.json")[0]
    if payload is None:
        raise UpdateError("지정한 업데이트 기록을 찾을 수 없습니다.")
    manifest = json.loads(payload)
    if not isinstance(manifest, dict) or manifest.get("schema") != 1 or manifest.get("id") != update_id:
        raise UpdateError("업데이트 기록의 형식 또는 식별자가 올바르지 않습니다.")
    operations = manifest.get("operations")
    names = set()
    if not isinstance(operations, list):
        raise UpdateError("업데이트 기록의 파일 목록이 올바르지 않습니다.")
    for item in operations:
        required = {"path", "before_hash", "release_hash", "before_mode"}
        if not isinstance(item, dict) or not required <= set(item):
            raise UpdateError("업데이트 기록의 파일 명세가 올바르지 않습니다.")
        relative = item["path"]
        before = item["before_hash"]
        release = item["release_hash"]
        mode = item["before_mode"]
        if (
            not isinstance(relative, str) or relative not in MANAGED or relative in names
            or not isinstance(release, str) or not re.fullmatch(r"[0-9a-f]{64}", release)
            or (before is not None and (not isinstance(before, str) or not re.fullmatch(r"[0-9a-f]{64}", before)))
            or (before is None and mode is not None)
            or (before is not None and (type(mode) is not int or not 0 <= mode <= 0o777))
        ):
            raise UpdateError("업데이트 기록의 파일 경로, 해시 또는 권한이 올바르지 않습니다.")
        names.add(relative)
    result = {"mode": "rollback" if apply else "rollback-preview", "update_id": update_id, "changes": []}

    def check():
        for item in sorted(operations, key=lambda item: item["path"] == VERSION):
            relative = item["path"]
            outcome = {"path": relative}
            partial = any(row["status"] in {"unsafe", "customized", "invalid_backup"}
                          for row in result["changes"])
            result["changes"].append(outcome)
            try:
                current = read(root, relative)[0]
                before = read(root, f"{journal}/before/{relative}")[0]
                if digest(before) != item["before_hash"]:
                    outcome["status"] = "invalid_backup"
                elif digest(current) == item["before_hash"]:
                    outcome["status"] = "restored"
                elif digest(current) != item["release_hash"]:
                    outcome["status"] = "customized"
                elif relative == VERSION and partial:
                    outcome["status"] = "retained"
                elif not apply:
                    outcome["status"] = "ready"
                else:
                    replace(root, relative, item["release_hash"], before, item["before_mode"], journal)
                    outcome["status"] = "rolled_back"
            except (OSError, UpdateError):
                outcome["status"] = "unsafe"
    if apply:
        with journal_lock(root):
            check()
    else:
        check()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vault", type=Path, help="기존 Vault 경로")
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument("--from-ref", help="이전에 적용된 프레임워크 커밋 또는 태그")
    operation.add_argument("--rollback", help="되돌릴 업데이트 기록 식별자")
    parser.add_argument("--apply", action="store_true", help="파일에 적용한다. 기본 동작은 변경 계획만 출력한다.")
    args = parser.parse_args()
    try:
        result = rollback(args.vault, args.rollback, apply=args.apply) if args.rollback else update(
            args.vault, args.from_ref, apply=args.apply
        )
    except subprocess.CalledProcessError:
        print("프레임워크의 기준 Git 리비전을 읽지 못했습니다.", file=sys.stderr)
        return 1
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f"Vault 업데이트 실패. {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(any(item["status"] in {"conflict", "unsafe", "invalid_backup"} for item in result["changes"]))


if __name__ == "__main__":
    raise SystemExit(main())
