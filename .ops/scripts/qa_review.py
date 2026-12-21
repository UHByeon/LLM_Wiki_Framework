"""Read-only evidence for periodic AAPF QA. Reports on stdout."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def git(*args: str) -> str:
    return subprocess.check_output(
        ["git", "--no-optional-locks", "-C", str(ROOT), *args], text=True, timeout=5
    ).strip()


def run(period: str) -> dict:
    references = ROOT / ".ops/aapf"
    manifest = json.loads((references / "manifest.json").read_text(encoding="utf-8"))
    mismatches = []
    for name, change in manifest["files"].items():
        target = references / name
        if not target.resolve().is_relative_to(references.resolve()):
            mismatches.append(name)
        elif not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != change["sha256"]:
            mismatches.append(name)
    result = {
        "period": period,
        "project": ROOT.name,
        "commit": git("rev-parse", "HEAD"),
        "origin_main": git("rev-parse", "refs/remotes/origin/main"),
        "dirty": bool(git("status", "--porcelain", "--untracked-files=all")),
        "state": manifest["initialization_status"],
        "references_ok": not mismatches,
        "reference_mismatches": mismatches,
        "checked_documents": [
            name for name in ("INTENT.md", "SPEC.md", "PLAN.md", "STATE.md", "TASKS.md", "REVIEW.md")
            if (ROOT / name).is_file()
        ],
    }
    if period == "monthly":
        result["framework_pin_present"] = (ROOT / "system/framework.json").is_file()
        result["tracked_count"] = len(git("ls-files").splitlines())
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("period", choices=["weekly", "monthly"])
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.period), ensure_ascii=False))
    except (OSError, KeyError, ValueError, subprocess.SubprocessError) as error:
        print(f"Review evidence could not be collected: {type(error).__name__}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
