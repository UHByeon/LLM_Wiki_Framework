"""Minimal project-local AAPF lifecycle adapter and dispatcher."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
MAX_INPUT = 262_144
POLICY = Path(__file__).with_name("policy.json")


def prepare(payload, root: Path, policy: dict) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("Event must be an object")
    event = payload.get("hook_event_name")
    if event not in policy["events"]:
        raise ValueError("Unsupported event")
    cwd = payload.get("cwd")
    workdir = Path(cwd).resolve() if isinstance(cwd, str) and Path(cwd).is_absolute() else None
    if workdir is None or not workdir.is_relative_to(root):
        raise ValueError("Event workspace is outside project")
    session = payload.get("session_id")
    if not isinstance(session, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", session):
        raise ValueError("Missing or invalid session ID")
    # Retain no prompt, command, path, or tool output. The hash tolerates exact retries.
    identity = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    event_id = hashlib.sha256(identity).hexdigest()
    turn = payload.get("turn_id")
    turn_hash = hashlib.sha256(turn.encode()).hexdigest() if isinstance(turn, str) else None
    return {"event_id": event_id, "event": event, "session_hash": hashlib.sha256(session.encode()).hexdigest(),
            "turn_hash": turn_hash, "handler": policy["events"][event]}


def record(root: Path, entry: dict, duration_ms: int) -> bool:
    workspace = root / ".wiki-runtime"
    database = workspace / "aapf-events.sqlite3"
    if workspace.is_symlink() or database.is_symlink():
        raise ValueError("Local event store may not be a symbolic link")
    workspace.mkdir(mode=0o700, exist_ok=True)
    with sqlite3.connect(database, timeout=0.75) as connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS events (
            event_id TEXT PRIMARY KEY, event TEXT NOT NULL, session_hash TEXT NOT NULL,
            turn_hash TEXT, handler TEXT NOT NULL, status TEXT NOT NULL, observed_at INTEGER NOT NULL,
            duration_ms INTEGER NOT NULL)""")
        cursor = connection.execute(
            """INSERT OR IGNORE INTO events VALUES
            (:event_id,:event,:session_hash,:turn_hash,:handler,:status,:observed_at,:duration_ms)""",
            entry | {"status": "observed", "observed_at": int(time.time()), "duration_ms": duration_ms},
        )
        return bool(cursor.rowcount)


def dispatch(payload, root: Path, policy: dict) -> dict:
    start = time.monotonic()
    entry = prepare(payload, root, policy)
    added = record(root, entry, int((time.monotonic()-start)*1000))
    # Stop records lifecycle only. QA and MAIN approve completion independently.
    if entry["event"] == "SessionStart" and added:
        return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext":
                "Resume from STATE.md, TASKS.md and the latest approved HANDOFF.md; read only applicable skills."}}
    return {}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manual", action="store_true", help="exercise event ingestion from a local fixture")
    args = parser.parse_args()
    event = None
    try:
        data = sys.stdin.buffer.read(MAX_INPUT + 1)
        if not 0 < len(data) <= MAX_INPUT:
            raise ValueError("Invalid payload size")
        payload = json.loads(data)
        event = payload.get("hook_event_name") if isinstance(payload, dict) else None
        policy = json.loads(POLICY.read_text(encoding="utf-8"))
        result = dispatch(payload, ROOT, policy)
        print(json.dumps(result))
    except (OSError, ValueError, sqlite3.Error):
        if event == "PreToolUse":
            print("The AAPF workspace guard could not validate this event.", file=sys.stderr)
            return 2
        print("AAPF lifecycle event could not be recorded.", file=sys.stderr)
        return 1 if args.manual else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
