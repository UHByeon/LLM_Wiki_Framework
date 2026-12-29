"""AAPF 정기 QA 증거를 읽기 전용으로 수집한다."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
REQUIRED_DOCS = ("INTENT.md", "SPEC.md", "PLAN.md", "STATE.md", "TASKS.md", "REVIEW.md")
ROUTERS = ("AGENTS.md", "templates/vault/AGENTS.md")
TREE_ENTRY = re.compile(r"^([ │]*)(?:├──|└──)\s+(.+?)(?:\s+·\s+.*)?$")


def git(*args: str) -> str:
    return subprocess.check_output(
        ["git", "--no-optional-locks", "-C", str(ROOT), *args], text=True, timeout=5
    ).strip()


def instruction_metrics(path: Path) -> dict:
    content = path.read_text(encoding="utf-8")
    counts = dict.fromkeys(("headings", "blank", "tree", "references", "instructions", "detail", "duplicate", "examples"), 0)
    seen = set()
    fence = None
    for line in content.splitlines():
        stripped = line.strip()
        if match := re.match(r"^(`{3,}|~{3,})", stripped):
            if fence is None:
                fence = match[1][0]
            elif fence == match[1][0]:
                fence = None
            counts["examples"] += 1
        elif re.match(r"^[ │]*(?:├──|└──)", line):
            counts["tree"] += 1
        elif fence is not None:
            counts["examples"] += 1
        elif not stripped:
            counts["blank"] += 1
        elif re.match(r"^#{1,6}\s", stripped):
            counts["headings"] += 1
        else:
            normalized = re.sub(r"^(?:[-*+] |\d+\. )", "", stripped)
            normalized = " ".join(normalized.casefold().split())
            if normalized in seen:
                counts["duplicate"] += 1
            elif re.search(r"\[[^]]+\]\([^)]+\)", stripped):
                counts["references"] += 1
            elif re.match(r"^(?:[-*+] |\d+\. )", stripped):
                counts["instructions"] += 1
            else:
                counts["detail"] += 1
            seen.add(normalized)
    total = sum(counts.values())
    body = total - counts["blank"] - counts["headings"]
    navigation = counts["tree"] + counts["references"]
    recommendation = "현재 구조 유지 권장"
    if counts["detail"] + counts["examples"] > navigation + counts["instructions"]:
        recommendation = "상세 내용 분리 권장"
    elif counts["duplicate"]:
        recommendation = "일부 경량화 권장"
    elif not navigation and body:
        recommendation = "구조 재정비 필요"
    return dict(counts, lines=total, bytes=len(content.encode("utf-8")), tokens=None,
                navigation_fraction=round(navigation / body, 3) if body else None,
                recommendation=recommendation)


def missing_tree_entries(path: Path) -> list[str]:
    """명시된 경로만 검증하므로 용도별로 축약한 목차를 허용한다."""
    root = path.parent.resolve()
    parents = []
    missing = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not (match := TREE_ENTRY.match(line)):
            parents = []
            continue
        indentation, entry = match.groups()
        depth = len(indentation) // 4
        parents = parents[:depth]
        parents.append(entry.strip().strip("`/").strip("`"))
        if "<" in entry or "…" in entry:
            continue
        target = root.joinpath(*parents)
        if len(indentation) % 4 or depth != len(parents) - 1 or not target.resolve().is_relative_to(root) or not target.exists():
            missing.append("/".join(parents))
    return missing


def inspect_references(root: Path) -> tuple[dict, list[str]]:
    references = root / ".ops/aapf"
    manifest = json.loads((references / "manifest.json").read_text(encoding="utf-8"))
    mismatches = []
    for name, change in manifest["files"].items():
        target = references / name
        if not target.resolve().is_relative_to(references.resolve()):
            mismatches.append(name)
        elif not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != change["sha256"]:
            mismatches.append(name)
    return manifest, mismatches


def run(period: str) -> dict:
    manifest, mismatches = inspect_references(ROOT)
    try:
        baseline = git("rev-parse", "--verify", "refs/remotes/origin/main")
    except subprocess.CalledProcessError:
        baseline = None
    result = {
        "period": period,
        "project": ROOT.name,
        "commit": git("rev-parse", "HEAD"),
        "origin_main": baseline,
        "dirty": bool(git("status", "--porcelain", "--untracked-files=all")),
        "state": manifest["initialization_status"],
        "references_ok": bool(manifest["files"]) and not mismatches,
        "reference_mismatches": mismatches,
        "instruction_metrics": {
            name: instruction_metrics(ROOT / name)
            for name in ROUTERS
            if (ROOT / name).is_file()
        },
        "missing_instruction_paths": {
            name: missing_tree_entries(ROOT / name)
            for name in ROUTERS
            if (ROOT / name).is_file()
        },
        "checked_documents": [
            name for name in REQUIRED_DOCS
            if (ROOT / name).is_file()
        ],
        "missing_documents": [name for name in (*REQUIRED_DOCS, *ROUTERS) if not (ROOT / name).is_file()],
    }
    if period == "monthly":
        result["framework_pin_present"] = (ROOT / "system/framework.json").is_file()
        result["tracked_count"] = len(git("ls-files").splitlines())
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("period", choices=["daily", "weekly", "monthly"])
    args = parser.parse_args()
    try:
        result = run(args.period)
        print(json.dumps(result, ensure_ascii=False))
        if (not result["references_ok"] or result["missing_documents"]
                or any(result["missing_instruction_paths"].values())):
            return 1
    except (OSError, KeyError, ValueError, subprocess.SubprocessError) as error:
        print(f"점검 증거 수집 실패 ({type(error).__name__})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
