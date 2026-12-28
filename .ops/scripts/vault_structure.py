"""Create a new Vault or check the versioned folder structure in place."""
from __future__ import annotations

import argparse
import fnmatch
import json
from pathlib import Path, PurePosixPath
import runpy
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "templates" / "vault"
SCHEMA = ROOT / "schemas" / "vault-structure.json"


def tracked_paths(vault: Path) -> list[str]:
    if not shutil.which("git"):
        return []
    root = subprocess.run(
        ["git", "-C", str(vault), "rev-parse", "--show-toplevel"],
        check=False, capture_output=True, text=True,
    )
    if root.returncode or Path(root.stdout.strip()).resolve() != vault.resolve():
        return []
    files = subprocess.check_output(["git", "-C", str(vault), "ls-files", "-z"])
    return [name for name in files.decode("utf-8").split("\0") if name]


def validate(vault: Path, schema: dict) -> list[str]:
    problems = []
    for group, expected_type, required in (
        ("required_directories", Path.is_dir, True),
        ("required_files", Path.is_file, True),
        ("optional_directories", Path.is_dir, False),
        ("optional_files", Path.is_file, False),
    ):
        for relative in schema[group]:
            path = vault / relative
            if (required or path.exists() or path.is_symlink()) and (
                not expected_type(path) or path.is_symlink()
            ):
                problems.append(f"Wrong or missing path type: {relative}")
    marker = vault / "system" / "vault-structure-version.txt"
    if marker.is_file() and marker.read_text(encoding="utf-8").strip() != schema["structure_version"]:
        problems.append("Vault structure version differs from the schema")
    ignores = vault / ".gitignore"
    if ignores.is_file():
        rules = set(ignores.read_text(encoding="utf-8").splitlines())
        problems.extend(f"Missing ignore rule: {item}" for item in schema["git_excludes"] if item not in rules)
    for name in tracked_paths(vault):
        parts = PurePosixPath(name).parts
        directory_rules = [item.rstrip("/") for item in schema["git_excludes"] if item.endswith("/")]
        file_rules = [item for item in schema["git_excludes"] if not item.endswith("/")]
        if any(item in parts[:-1] for item in directory_rules) or any(
            fnmatch.fnmatchcase(parts[-1], rule) for rule in file_rules
        ):
            problems.append(f"Git tracks a local-only file: {name}")
    return problems


def main() -> int:
    if len(sys.argv) == 1 or sys.argv[1] in ("setup", "paths", "personal-setup", "personal-paths"):
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        doctor = runpy.run_path(str(TEMPLATE / "system/tools/doctor.py"))
        return doctor["configure_paths"](
            sys.argv[1:] or ["setup"], framework=ROOT,
            check=lambda path: validate(path, schema),
        )

    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="setup: 기기별 두 경로 연결 (기본값), paths: 저장된 경로 검사",
    )
    parser.add_argument("action", choices=["create", "check"])
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    try:
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        target = args.path.expanduser().absolute()
        if args.action == "create":
            if target.exists() or target.is_symlink():
                raise FileExistsError(f"Existing destination: {target}")
            problems = validate(TEMPLATE, schema)
            if problems:
                raise ValueError("\n".join(problems))
            shutil.copytree(TEMPLATE, target)
        problems = validate(target, schema)
        if problems:
            raise ValueError("\n".join(problems))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(error, file=sys.stderr)
        return 1
    print(f"Vault structure {schema['structure_version']} verified: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
