"""운영자 프로필의 선택 항목을 기기 내에서 갱신한다."""

from __future__ import annotations

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys


FIELDS = ("goals", "preferences", "projects", "scope")
PREFERENCES = {"language", "detail", "review_cadence", "search_mode", "sharing", "retention", "notes"}
PROJECT = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def _location(root):
    root = Path(root).resolve(strict=True)
    version = root / "system/vault-structure-version.txt"
    ignore = root / ".gitignore"
    if (
        version.parent.is_symlink()
        or version.is_symlink()
        or not version.is_file()
        or not version.read_text(encoding="utf-8").strip()
        or ignore.is_symlink()
        or not ignore.is_file()
        or ".wiki-runtime/" not in ignore.read_text(encoding="utf-8").splitlines()
    ):
        raise ValueError("Vault 구조 버전과 로컬 운영 경로의 Git 제외 규칙을 확인하세요.")
    runtime = root / ".wiki-runtime"
    database = runtime / "operator-profile.sqlite3"
    for path, allowed in ((runtime, stat.S_ISDIR), (database, stat.S_ISREG)):
        if not path.exists() and not path.is_symlink():
            continue
        info = path.lstat()
        owner = not hasattr(os, "geteuid") or info.st_uid == os.geteuid()
        if not allowed(info.st_mode) or not owner or (path == database and info.st_nlink != 1):
            raise ValueError("프로필 저장 경로는 운영자가 소유한 실제 로컬 폴더와 파일이어야 합니다.")
        if os.name == "posix" and info.st_mode & (0o022 if path == runtime else 0o077):
            raise ValueError("로컬 프로필 폴더와 파일의 접근 권한을 확인하세요.")
    return database


def _values(changes):
    if not isinstance(changes, dict) or set(changes) - set(FIELDS):
        raise ValueError("목표, 선호, 프로젝트와 범위 항목만 갱신할 수 있습니다.")
    normalized = {}
    for key, value in changes.items():
        if key == "preferences":
            if not isinstance(value, dict) or set(value) - PREFERENCES or any(
                item is not None and not isinstance(item, str) for item in value.values()
            ):
                raise ValueError("지원되는 선호 항목에 텍스트 또는 명시적인 삭제 값(null)을 사용하세요.")
            normalized[key] = {name: item.strip() if item is not None else None
                               for name, item in value.items()}
        else:
            if not isinstance(value, list) or any(not isinstance(item, str) or not item.strip() for item in value):
                raise ValueError("목표, 프로젝트와 범위는 비어 있지 않은 텍스트의 배열로 입력하세요.")
            items = list(dict.fromkeys(item.strip() for item in value))
            if key == "projects" and any(not PROJECT.fullmatch(item) for item in items):
                raise ValueError("프로젝트에는 소문자 영문·숫자·하이픈 식별자를 사용하세요.")
            normalized[key] = items
    return normalized


def _state(profile):
    missing = [name for name in FIELDS if not profile.get(name)]
    return {
        "profile": profile, "missing": missing,
        "status": "unstarted" if len(missing) == len(FIELDS) else "partial" if missing else "configured",
    }


def _load(database):
    row = database.execute("SELECT value FROM profile WHERE id=1").fetchone()
    return json.loads(row[0]) if row else {}


def read_profile(root: Path):
    """현재 프로필을 읽으며 신규 로컬 상태를 만들지 않는다."""
    database = _location(root)
    if not database.exists():
        return _state({})
    with closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)) as connection:
        return _state(_load(connection))


def personal_registered(root):
    from doctor import read_settings,settings_file
    return str(Path(root).resolve()) in read_settings(settings_file()).get("personal",{})


def update_profile(root: Path, patch: dict):
    """입력한 설정만 적용하며 출처 등록이나 접근 권한을 변경하지 않는다."""
    if personal_registered(root):
        raise ValueError("PersonalVault 등록 후 기존 프로필은 읽기 전용입니다. 개인 관측 제안 경로를 사용하세요.")
    changes = _values(patch)
    if not changes:
        return read_profile(root)
    database = _location(root)
    database.parent.mkdir(mode=0o700, exist_ok=True)
    try:
        descriptor = os.open(database, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        pass
    else:
        os.close(descriptor)
    database = _location(root)
    with closing(sqlite3.connect(f"{database.as_uri()}?mode=rw", uri=True)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("CREATE TABLE IF NOT EXISTS profile(id INTEGER PRIMARY KEY, value TEXT NOT NULL)")
        profile = _load(connection)
        if "preferences" in changes:
            preferences = profile.setdefault("preferences", {})
            for key, value in changes.pop("preferences").items():
                if value is None or not value:
                    preferences.pop(key, None)
                else:
                    preferences[key] = value
        profile.update(changes)
        connection.execute("INSERT OR REPLACE INTO profile VALUES (1,?)", (json.dumps(profile, ensure_ascii=False),))
        return _state(profile)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vault", type=Path, default=Path.cwd(), help="대상 Vault 경로")
    parser.add_argument("action", choices=("show", "update"), help="프로필 조회 또는 부분 갱신")
    args = parser.parse_args()
    try:
        result = read_profile(args.vault) if args.action == "show" else update_profile(args.vault, json.load(sys.stdin))
    except (OSError, ValueError, sqlite3.Error) as error:
        print(f"프로필 처리 실패. {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
