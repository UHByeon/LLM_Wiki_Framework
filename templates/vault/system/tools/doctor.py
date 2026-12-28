from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import sqlite3
import subprocess
import sys
import tempfile


def check_fts5() -> dict[str, str | bool]:
    result = {"version": sqlite3.sqlite_version, "fts5": False}
    try:
        with sqlite3.connect(":memory:") as database:
            database.execute("CREATE VIRTUAL TABLE fts_probe USING fts5(body)")
            database.execute("INSERT INTO fts_probe VALUES (?)", ("wikiprobe",))
            result["fts5"] = database.execute(
                "SELECT count(*) FROM fts_probe WHERE fts_probe MATCH ?",
                ("wikiprobe",),
            ).fetchone()[0] == 1
    except sqlite3.Error as error:
        result["reason"] = str(error)
    return result


def main() -> None:
    executable_names = ("git", "rg", "sqlite3", "node", "npm", "uv", "qmd", "graphify")
    report = {
        "python_sqlite": check_fts5(),
        "executables": {name: shutil.which(name) for name in executable_names},
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))


def settings_file() -> Path:
    host = hashlib.sha256(platform.node().encode()).hexdigest()[:16]
    return Path.home() / ".config" / "llm-wiki-framework" / f"paths-{host}.json"


def read_settings(file: Path) -> dict:
    if file.is_symlink():
        raise ValueError("설정 파일에 심볼릭 링크를 사용할 수 없습니다.")
    if not file.exists():
        return {"version": 1, "frameworks": {}, "vaults": {}}
    data = json.loads(file.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError("설정 형식을 확인하세요.")
    for group in ("frameworks", "vaults"):
        if not isinstance(data.get(group), dict) or any(
            not isinstance(v, str) or not Path(v).is_absolute() for v in data[group].values()
        ):
            raise ValueError("설정에 저장된 경로를 확인하세요.")
    if not isinstance(data.get("rawstore_ids",{}),dict) or not isinstance(data.get("personal",{}),dict):
        raise ValueError("추가 저장소 설정 형식 오류")
    for path, ident in data.get("rawstore_ids", {}).items():
        if not Path(path).is_absolute() or not isinstance(ident,str) or len(ident)!=32 or any(c not in "0123456789abcdef" for c in ident):
            raise ValueError("RawStore 식별자 설정 오류")
    for path, item in data.get("personal", {}).items():
        if (not Path(path).is_absolute() or not isinstance(item,dict) or set(item)!={"path","id"}
                or not isinstance(item["path"],str) or not Path(item["path"]).is_absolute()
                or not isinstance(item["id"],str) or len(item["id"])!=32 or any(c not in "0123456789abcdef" for c in item["id"])):
            raise ValueError("PersonalVault 설정 오류")
    return data

def write_settings(file: Path, data: dict) -> None:
    file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=file.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, file)
    finally:
        tmp.unlink(missing_ok=True)


def user_path(value: str) -> Path:
    value = value.strip()
    if not value:
        raise ValueError("빈 경로는 저장하지 않습니다.")
    path = Path(value).expanduser()
    if path.is_symlink():
        raise ValueError("저장소 루트는 링크 대신 실제 경로를 지정하세요.")
    return path.resolve()


def check_locations(raw: Path, vault: Path, config: Path, framework: Path | None, prior: dict):
    roots = [raw, vault, config.parent.resolve()]
    for old_vault, old_raw in prior.items():
        if Path(old_vault) == vault:
            continue
        for a, b in ((raw, Path(old_vault)), (vault, Path(old_raw))):
            if a.is_relative_to(b) or b.is_relative_to(a):
                raise ValueError("다른 설정의 원본과 Vault 경로가 겹칩니다.")
    if any((parent / ".git").exists() for parent in config.resolve().parents):
        raise ValueError("기기별 설정은 Git 저장소 외부에서만 저장할 수 있습니다.")
    if framework:
        roots.append(framework)
    for i, path in enumerate(roots):
        if path.exists() and not path.is_dir():
            raise ValueError(f"폴더가 아닌 경로입니다: {path}")
        if any(path.is_relative_to(other) or other.is_relative_to(path)
               or (path.exists() and other.exists() and path.samefile(other))
               for other in roots[:i]):
            raise ValueError("RawStore, KnowledgeVault, 설정 폴더, Framework 경로는 겹칠 수 없습니다.")
    if any((parent / ".git").exists() or (parent / ".git").is_symlink()
           for parent in [raw, *raw.parents]):
        raise ValueError("RawStore는 Git 작업 트리 밖에 지정하세요.")
    if any((p / "system/vault-structure-version.txt").exists() for p in (raw, *raw.parents)):
        raise ValueError("다른 Vault 내부를 RawStore로 지정할 수 없습니다.")
    if any((p / "system/vault-structure-version.txt").exists() for p in vault.parents):
        raise ValueError("다른 Vault 안에 새 Vault를 만들 수 없습니다.")


def check_standalone(vault: Path) -> list[str]:
    folders = ["system", "archive", "llm_wiki_knowledge", "llm_wiki_project"] + [
        f"llm_wiki_{domain}/{area}" for domain in ("knowledge", "project")
        for area in ("raw", "wiki", "project")
    ]
    files = [".gitignore", "AGENTS.md", "whoami.md", "log.md", "system/vault-structure-version.txt",
             "system/projects.json", "llm_wiki_project/project/index.md"]
    problems = []
    for items, expected_type in ((folders, Path.is_dir), (files, Path.is_file)):
        for item in items:
            path = vault / item
            if path.is_symlink() or not expected_type(path):
                problems.append(f"Vault 구조 확인 필요: {item}")
    if not problems:
        version = (vault / "system/vault-structure-version.txt").read_text(encoding="utf-8").strip()
        if version != "1.0.0":
            problems.append("지원하지 않는 Vault 구조 버전입니다.")
        rules = set((vault / ".gitignore").read_text(encoding="utf-8").splitlines())
        required = {".DS_Store", ".obsidian/", ".qmd/", ".graphify/", "graphify-out/",
                    ".wiki-runtime/", ".local/", "__pycache__/", "*.sqlite", "*.sqlite3",
                    "*.db", "*.pdf", ".env", ".env.*"}
        problems.extend(f"Git 제외 규칙 누락: {rule}" for rule in sorted(required - rules))
    return problems


def configure_personal(argv, *, framework=None):
    """Opt-in PersonalVault setup; the legacy two-path contract remains unchanged."""
    from wiki_local import distinct, root_path
    from wiki_personal import initialize, check_personal
    parser = argparse.ArgumentParser(description="별도 PersonalVault 경로 설정")
    parser.add_argument("action", choices=("personal-setup","personal-paths"))
    parser.add_argument("--personal-vault")
    parser.add_argument("--create-missing", action="store_true")
    parser.add_argument("--reconfigure", action="store_true")
    args=parser.parse_args(argv)
    try:
        file=settings_file(); data=read_settings(file)
        here=Path(__file__).resolve().parents[2]
        known=data["frameworks"].get(str(framework)) if framework else str(here)
        if not known or known not in data["vaults"]:
            raise ValueError("먼저 기존 RawStore 및 KnowledgeVault 경로를 설정하세요.")
        vault=root_path(known); raw=Path(data["vaults"][known])
        check_locations(raw,vault,file,framework,data["vaults"])
        mapping=data.setdefault("personal",{})
        saved=mapping.get(known)
        reuse=saved and not args.reconfigure and args.personal_vault is None
        if args.action=="personal-paths" and not reuse:
            raise ValueError("개인 볼트가 등록되지 않았습니다.")
        path=user_path(saved["path"] if reuse else args.personal_vault or input("PersonalVault 루트 경로: "))
        distinct(raw,vault,path,file.parent,framework)
        for other_vault,other_raw in data["vaults"].items():
            if other_vault!=known:
                distinct(path,Path(other_vault),Path(other_raw))
        for other_vault,item in mapping.items():
            if other_vault!=known and Path(item["path"])!=path:
                distinct(path,Path(item["path"]))
        if not path.exists():
            if reuse or not path.parent.is_dir() or path.parent==Path("/Volumes"):
                raise ValueError("PersonalVault 연결 또는 상위 폴더를 확인하세요.")
            if not args.create_missing and input("개인 볼트를 로컬에 만들까요? [y/N] ").strip().lower() not in {"y","yes","예"}:
                return 2
            path.mkdir(mode=0o700)
        if reuse:
            ident=check_personal(path)[1]
            if ident!=saved["id"]: raise ValueError("등록한 개인 볼트 식별자가 다릅니다.")
        elif (path/"system/personal-vault.json").exists():
            ident=check_personal(path)[1]
        else:
            if any(path.iterdir()): raise ValueError("개인 볼트 생성은 빈 폴더에서만 진행합니다.")
            ident=initialize(path)
        if not reuse:
            mapping[known]={"path":str(path),"id":ident}
            write_settings(file,data)
        print(json.dumps({"personal_vault":str(path),"id":ident},ensure_ascii=False))
        return 0
    except (EOFError,KeyboardInterrupt):
        return 2
    except (OSError,ValueError,KeyError,TypeError) as error:
        print("개인 볼트 설정 실패:",error,file=sys.stderr)
        return 1


def configure_paths(argv, *, framework=None, check=check_standalone) -> int:
    """Set device paths from the Framework or an already checked-out Vault."""
    if argv and argv[0] in {"personal-setup","personal-paths"}:
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        return configure_personal(argv,framework=framework)
    parser = argparse.ArgumentParser(description="기기별 RawStore 및 KnowledgeVault 설정")
    parser.add_argument("action", choices=("setup", "paths"))
    parser.add_argument("--rawstore")
    parser.add_argument("--vault")
    parser.add_argument("--reconfigure", action="store_true")
    parser.add_argument("--create-missing", action="store_true", help="없는 마지막 폴더 생성을 확인함")
    args = parser.parse_args(argv)
    if args.action == "paths" and (args.rawstore is not None or args.vault is not None
                                   or args.reconfigure or args.create_missing):
        parser.error("paths는 저장된 경로만 확인합니다.")
    try:
        file = settings_file()
        data = read_settings(file)
        here = Path(__file__).resolve().parents[2]
        if not framework and (here.parent.name == "templates"
                              and (here.parent.parent / "schemas/vault-structure.json").is_file()):
            raise ValueError("빈 템플릿입니다. Framework 루트에서 vault_structure.py setup을 실행하세요.")
        known = data["frameworks"].get(str(framework)) if framework else str(here)
        saved = data["vaults"].get(known)
        reuse = bool(saved and not args.reconfigure and args.rawstore is None and args.vault is None)
        if reuse:
            raw, vault = user_path(saved), user_path(known)
            if str(raw) != saved or str(vault) != known:
                raise ValueError("저장된 경로가 변경됐습니다. setup --reconfigure 로 확인하세요.")
        elif args.action == "paths":
            print("이 기기와 위치에 대한 설정이 없습니다. setup 실행이 필요합니다.", file=sys.stderr)
            return 2
        else:
            raw = user_path(args.rawstore if args.rawstore is not None else input("RawStore 원본 폴더 경로: "))
            hint = "" if framework else f" [Enter = {here}]"
            answer = args.vault if args.vault is not None else input(f"KnowledgeVault 루트 경로{hint}: ")
            vault = here if not framework and not answer.strip() else user_path(answer)
        if not framework and vault != here:
            raise ValueError("선택한 KnowledgeVault의 루트에서 다시 실행하세요.")
        check_locations(raw, vault, file, framework, data["vaults"])
        for owner,item in data.get("personal",{}).items():
            personal=Path(item["path"]).resolve()
            if any(a.is_relative_to(personal) or personal.is_relative_to(a) for a in (raw,vault)):
                raise ValueError("등록된 PersonalVault와 경로가 겹칩니다.")
        if reuse and not vault.is_dir():
            raise ValueError("KnowledgeVault 미연결. 이동했다면 setup --reconfigure 를 실행하세요.")
        source = vault
        if not vault.exists():
            if not framework:
                raise ValueError("KnowledgeVault가 없습니다.")
            source = framework / "templates/vault"
        problems = check(source)
        if problems:
            raise ValueError("\n".join(problems))
        if reuse and not raw.is_dir():
            print("RawStore 미연결. 원본 검증은 보류하고 기존 Markdown만 사용하세요.", file=sys.stderr)
            return 2
        if not reuse:
            missing = [p for p in (raw, vault) if not p.exists()]
            if any(not p.parent.is_dir() or p.parent == Path("/Volumes") for p in missing):
                raise ValueError("상위 폴더 또는 외장 디스크 연결을 확인하세요. 경로를 만들지 않았습니다.")
            if missing and not args.create_missing:
                print("새로 만들 폴더:", *missing, sep="\n")
                if input("이 폴더를 생성할까요? [y/N] ").strip().lower() not in ("y", "yes", "예"):
                    print("취소했습니다. 기존 경로를 유지합니다.", file=sys.stderr)
                    return 2
            if raw in missing:
                raw.mkdir(mode=0o700)
            if vault in missing:
                shutil.copytree(source, vault)
                problems = check(vault)
                if problems:
                    raise ValueError("\n".join(problems))
            if framework:
                data["frameworks"][str(framework)] = str(vault)
            data["vaults"][str(vault)] = str(raw)
            write_settings(file, data)
        print(json.dumps({"rawstore": str(raw), "knowledge_vault": str(vault)}, ensure_ascii=False))
        return 0
    except (EOFError, KeyboardInterrupt):
        print("경로 설정을 중단했습니다.", file=sys.stderr)
        return 2
    except (ValueError, OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    if len(sys.argv) > 1:
        raise SystemExit(configure_paths(sys.argv[1:]))
    main()
