from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import PurePosixPath


def git(*args: str) -> bytes:
    result = subprocess.run(["git", *args], capture_output=True, check=False)
    if result.returncode:
        reason = result.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(reason or f"Git 명령이 실패했습니다. {args[0]}")
    return result.stdout


def commit_at(ref: str) -> str:
    return git("rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}").decode().strip()


def blob_at(commit: str, path: str) -> bytes:
    return git("cat-file", "blob", f"{commit}:{path}")


def read_object(content: bytes, description: str) -> dict:
    value = json.loads(content)
    if not isinstance(value, dict):
        raise ValueError(f"{description}은 JSON 객체여야 합니다.")
    return value


def added_paths(base: str, head: str) -> list[str]:
    ancestor = git("merge-base", base, head).decode().strip()
    raw = git("diff", "--name-status", "-z", "--no-renames", ancestor, head, "--")
    fields = raw.rstrip(b"\0").split(b"\0") if raw else []
    if not fields or len(fields) % 2:
        raise ValueError("검사할 브랜치 변경이 없거나 변경 목록을 읽을 수 없습니다.")
    paths = []
    for status, path in zip(fields[::2], fields[1::2]):
        decoded = path.decode("utf-8")
        if status != b"A":
            raise ValueError(f"기존 파일 변경·이동·삭제는 접수 PR 범위를 벗어납니다. {decoded}")
        paths.append(decoded)
    return paths


def check_raw_intake(project: str, base_ref: str, head_ref: str) -> tuple[str, int]:
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", project):
        raise ValueError("프로젝트 slug는 영문 소문자와 숫자, 하이픈으로 입력합니다.")

    base, head = commit_at(base_ref), commit_at(head_ref)
    registry = read_object(blob_at(base, "system/projects.json"), "프로젝트 권한 목록")
    roles = registry.get("projects")
    if not isinstance(roles, dict) or roles.get(project) != "Contributor":
        raise ValueError(f"기준 커밋에서 Contributor로 등록된 프로젝트가 아닙니다. {project}")

    prefix = ("llm_wiki_project", "raw", "inbox", project)
    paths = added_paths(base, head)
    batches: set[str] = set()
    normalized: set[str] = set()
    for path in paths:
        parts = PurePosixPath(path).parts
        if len(parts) < 6 or parts[:4] != prefix:
            raise ValueError(f"프로젝트의 raw 접수 경로를 벗어납니다. {path}")
        batch = parts[4]
        if not re.fullmatch(r"[a-z0-9]+(?:[-_][a-z0-9]+)*", batch):
            raise ValueError(f"배치 ID는 영문 소문자, 숫자, 하이픈, 밑줄로 작성합니다. {batch}")
        batches.add(batch)

        key = unicodedata.normalize("NFC", path).casefold()
        if key in normalized:
            raise ValueError(f"대소문자 또는 유니코드 정규화가 충돌하는 경로입니다. {path}")
        normalized.add(key)
        tree_row = git("--literal-pathspecs", "ls-tree", "-z", head, "--", path)
        if not tree_row.startswith(b"100644 blob ") or tree_row.count(b"\0") != 1:
            raise ValueError(f"접수 파일 형식은 일반 Git 파일이어야 합니다. {path}")

    if len(batches) != 1:
        raise ValueError("한 PR에는 한 프로젝트의 자료 배치 하나만 제출합니다.")
    batch = batches.pop()
    root = "/".join((*prefix, batch))
    manifest_path = f"{root}/manifest.json"
    if manifest_path not in paths:
        raise ValueError("배치에 manifest.json을 추가합니다.")
    manifest = read_object(blob_at(head, manifest_path), "배치 매니페스트")
    if manifest.get("schema_version") != 1 or manifest.get("project") != project or manifest.get("batch_id") != batch:
        raise ValueError("매니페스트의 버전, 프로젝트, 배치 ID를 실제 경로와 맞춥니다.")

    source = manifest.get("source")
    if not isinstance(source, dict) or any(
        not isinstance(source.get(key), str) or not source[key].strip()
        for key in ("locator", "revision")
    ):
        raise ValueError("매니페스트에 원본 위치와 커밋 또는 버전을 기록합니다.")

    payloads = {path.removeprefix(f"{root}/"): path for path in paths if path != manifest_path}
    file_hashes = manifest.get("files")
    if not payloads or not isinstance(file_hashes, dict) or set(file_hashes) != set(payloads):
        raise ValueError("매니페스트 파일 목록과 PR에 추가한 자료 목록이 일치해야 합니다.")
    for relative, path in payloads.items():
        if PurePosixPath(relative).suffix.lower() not in (".md", ".txt"):
            raise ValueError(f"원본 접수 배치의 자료는 Markdown 또는 텍스트로 제출합니다. {relative}")
        actual = hashlib.sha256(blob_at(head, path)).hexdigest()
        if file_hashes[relative] != actual:
            raise ValueError(f"매니페스트 해시와 커밋의 파일 바이트가 일치하지 않습니다. {relative}")

    return root, len(payloads)


def main() -> int:
    parser = argparse.ArgumentParser(description="한 프로젝트의 신규 raw 배치 PR을 검증합니다.")
    parser.add_argument("--project", required=True)
    parser.add_argument("--base", required=True, help="위키 게시본의 기준 브랜치 또는 커밋")
    parser.add_argument("--head", default="HEAD", help="검토할 접수 브랜치 또는 커밋")
    args = parser.parse_args()
    try:
        path, count = check_raw_intake(args.project, args.base, args.head)
    except (UnicodeError, ValueError, FileNotFoundError) as error:
        print(f"접수 검사 실패. {error}", file=sys.stderr)
        return 1
    print(f"접수 검사 통과. {path}, 자료 {count}개")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
