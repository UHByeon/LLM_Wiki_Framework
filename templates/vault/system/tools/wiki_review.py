"""Read trusted, scoped JSON from stdin. Emit proposals only. Never writes to the Vault."""
from collections import Counter, defaultdict
import argparse
import json
import sys

SOURCES = {"gmail", "drive", "github", "notion", "zotero", "youtube", "pdf", "local"}
CHECKS = "missing metadata duplicate links conflict orphan instructions views inactive".split()


def intake(data):
    seen = set(tuple(x) for x in data.get("received", []))
    out = []
    for r in data["items"]:
        source = r["source"]
        if source not in SOURCES or source not in data["enabled"]:
            continue
        key = (source, r["id"], r["revision"])
        if not all(isinstance(v, str) and v.strip() for v in key):
            raise ValueError("stable source ID and revision required")
        if key not in seen:
            seen.add(key)
            out.append(dict(source=source, id=key[1], revision=key[2], state="pending"))
    return out


def verified(r):
    return (r.get("status") == "approved" and r.get("readable") is True
            and bool((r.get("comment") or "").strip()) and bool(r.get("revision"))
            and r["revision"] == r.get("approved_revision"))


def views(data):
    docs = [r for r in data["documents"] if verified(r)]
    out = []
    for v in data["views"]:
        filters = v["filters"]
        if not set(filters) <= {"domain", "project", "type", "tag"}:
            raise ValueError("unsupported filter")
        matches = [r for r in docs if all(
            (val in r.get("tags", []) if k == "tag" else r.get(k) == val)
            for k, val in filters.items())]
        updated = [r for r in matches if v.get("versions", {}).get(r["id"]) != r["revision"]]
        versions = {r["id"]: r["revision"] for r in matches}
        out.append(dict(name=v["name"], versions=versions, changed=len(updated),
                        refresh=not v.get("summary") or len(updated) > 5 or
                        bool(set(v.get("versions", {})) - set(versions)),
                        digest=[{"id": r["id"], "summary": r["summary"]} for r in
                                sorted(matches, key=lambda x: x["updated"], reverse=True)[:10]]))
    return out


def patterns(data):
    votes = defaultdict(dict)
    for r in data["decisions"]:
        if verified(r) and r.get("actor") == "user":
            votes[(r["source"], r["type"])][r["id"]] = r["category"]
    out = []
    for key, rows in votes.items():
        category, count = Counter(rows.values()).most_common(1)[0]
        if count >= 3 and count == len(rows) and [*key, category] not in data.get("ignored", []):
            out.append(dict(source=key[0], type=key[1], suggest=category, evidence=list(rows),
                            state="proposal"))
    return out


def score(data):
    counts = data["counts"]
    if set(counts) - set(CHECKS) or any(type(n) is not int or n < 0 for n in counts.values()):
        raise ValueError("invalid counts")
    deductions = {k: min(25, n * (5 if k in ("missing", "metadata", "links") else 1))
                  for k, n in counts.items()}
    missing = sorted(set(CHECKS) - set(counts))
    return dict(deductions=deductions, unchecked=missing,
                score=None if missing else max(0, 100 - sum(deductions.values())))


if __name__ == "__main__":
    actions = {"intake": intake, "views": views, "patterns": patterns, "score": score}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=actions)
    action = parser.parse_args().action
    print(json.dumps(actions[action](json.load(sys.stdin)), ensure_ascii=False, indent=2))
