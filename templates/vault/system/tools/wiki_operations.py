"""승인 범위 뷰와 운영 지침을 읽고 실제 점검 근거를 수집한다."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys
from urllib.parse import unquote


LINKS = re.compile(r"\[[^\]\n]+\]\(([^\s)]+)\)")
WIKILINKS = re.compile(r"\[\[([^\]|#]+)(?:[^\]]*)\]\]")
HEADINGS = re.compile(r"^#{1,6}\s")
VIEW_FILTERS = frozenset(("domain", "project", "source_type", "tag", "entity", "since", "until"))
SEOUL = timezone(timedelta(hours=9))


def instruction_metrics(path: Path, previous: dict | None = None) -> dict:
    content = path.read_text(encoding="utf-8")
    counts = dict.fromkeys(("heading", "blank", "tree", "references", "required", "detail", "code"), 0)
    duplicates = Counter()
    fenced = None
    for line in content.splitlines():
        line = line.strip()
        if line.startswith(("```", "~~~")):
            if fenced == line[:3]:
                fenced = None
            elif fenced is None:
                fenced = line[:3]
            counts["code"] += 1
        elif fenced:
            counts["tree" if re.match(r"^[│├└─]", line) else "code"] += 1
        elif not line:
            counts["blank"] += 1
        elif HEADINGS.match(line):
            counts["heading"] += 1
        elif LINKS.search(line):
            counts["references"] += 1
        elif line.startswith(("-", "*")) and len(line) <= 180:
            counts["required"] += 1
        else:
            counts["detail"] += 1
        if line and not fenced and not HEADINGS.match(line):
            duplicates[re.sub(r"\s+", " ", line).casefold()] += 1
    lines = sum(counts.values())
    outline = counts["tree"] + counts["references"]
    body = counts["required"] + counts["detail"] + counts["code"]
    repeated = sum(n - 1 for line, n in duplicates.items() if len(line) > 12 and n > 1)
    detailed = counts["detail"] + counts["code"]
    if detailed > outline + counts["required"] and repeated:
        assessment = "구조 재정비 필요"
    elif detailed > outline + counts["required"]:
        assessment = "상세 내용 분리 권장"
    elif repeated or detailed > outline:
        assessment = "일부 경량화 권장"
    else:
        assessment = "현재 구조 유지 권장"
    try:
        import tiktoken
    except ImportError:
        tokens = None
    else:
        tokens = len(tiktoken.get_encoding("o200k_base").encode_ordinary(content))
    return {"lines": lines, "delta": lines - previous["lines"] if previous and "lines" in previous else None,
            "bytes": len(content.encode()), **counts, "duplicate": repeated, "tokens": tokens,
            "outline_ratio": outline / (outline + body) if outline + body else None,
            "assessment": assessment, "sha256": hashlib.sha256(content.encode()).hexdigest()}


def reference_problems(root: Path, relative: str) -> list[dict]:
    path = root / relative
    out = []
    fenced = False
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        if fenced:
            continue
        for target in LINKS.findall(line):
            name = target.split("#", 1)[0]
            if not name or re.match(r"^[\w+.-]+:", name):
                continue
            candidate = (path.parent / unquote(name)).resolve()
            if not candidate.is_relative_to(root) or not candidate.exists():
                out.append({"file": relative, "line": line_no, "target": name})
    return out


def review_settings(root: Path):
    path = root / ".wiki-runtime/review-settings.json"
    if path.is_symlink() or not path.is_file():
        return {}
    if path.stat().st_size > 1024 * 1024:
        raise ValueError("점검 설정이 크기 제한을 초과했습니다.")
    record = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(record, dict):
        raise ValueError("점검 설정은 JSON 객체여야 합니다.")
    return record


def missing_inputs(root: Path, settings: dict):
    expected = settings.get("expected_inputs")
    if not isinstance(expected, list):
        return None
    def identities(items):
        if any(not isinstance(record, list) or len(record) != 3
               or any(not isinstance(value, str) or not value for value in record) for record in items):
            raise ValueError("예정 자료는 출처·범위·항목 ID 세 값으로 지정하세요.")
        return {tuple(record) for record in items}
    intended = identities(expected) - identities(settings.get("excluded_inputs", []))
    if not intended:
        return 0
    db_path = root / ".wiki-runtime/intake.sqlite3"
    if not db_path.is_file() or db_path.is_symlink():
        return None
    with closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)) as db:
        observed = set(db.execute("SELECT name,scope FROM source WHERE enabled AND last_success IS NOT NULL"))
        if any(item[:2] not in observed for item in intended):
            return None
        received = set(db.execute("SELECT source,scope,item FROM queue"))
    return len(intended - received)


def context_proposals(root: Path, invalid: list[dict], settings: dict):
    options = [{"file": item["file"], "line": item["line"], "before": item["target"], "after": None,
                "evidence": "로컬 상대 링크가 확인되지 않았습니다.", "view": None,
                "estimated_lines": 0, "estimated_tokens": None} for item in invalid]
    router = root / "AGENTS.md"
    rules = defaultdict(list)
    for number, line in enumerate(router.read_text(encoding="utf-8").splitlines(), 1):
        value = re.sub(r"\s+", " ", line.strip())
        if len(value) >= 30 and value.startswith("-"):
            rules[value].append(number)
    for value, lines in rules.items():
        if len(lines) < 2:
            continue
        repeated = lines[1:]
        options.append({"file": "AGENTS.md", "line": repeated[0], "lines": repeated,
                        "before": "\n".join([value] * len(repeated)), "after": "",
                        "evidence": f"AGENTS.md:{lines[0]}에 같은 규칙이 있습니다.", "view": None,
                        "estimated_lines": len(repeated), "estimated_tokens": None})
    decisions = settings.get("context_decisions", {})
    if not isinstance(decisions, dict):
        raise ValueError("이전 개선 결정은 제안 ID별 객체로 기록하세요.")
    proposals = []
    occurrences = Counter()
    for option in options:
        signature = tuple(option[key] for key in ("file", "before", "after"))
        occurrences[signature] += 1
        identity = hashlib.sha256(json.dumps([*signature, occurrences[signature]],
                                             ensure_ascii=False).encode()).hexdigest()
        previous = decisions.get(identity)
        if previous not in ("applied", "ignored"):
            proposals.append(option | {"id": identity, "previous": previous, "decision": "pending"})
    return proposals[:5]


class Views:
    def __init__(self, root: Path):
        from wiki_store import Store
        self.store = Store(root)
        self.root = root.resolve()
        self.path = self.root / ".wiki-runtime/views.sqlite3"
        if self.path.is_symlink():
            raise ValueError("저장 뷰의 심볼릭 링크는 허용하지 않습니다.")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS views(name TEXT PRIMARY KEY, filters TEXT NOT NULL, "
                       "versions TEXT, summary TEXT)")
            db.execute("UPDATE views SET summary='[]' WHERE summary IS NOT NULL AND summary!='[]'")

    def definitions(self) -> list[dict]:
        with closing(sqlite3.connect(self.path)) as db:
            return [{"name": name, "filters": json.loads(filters)}
                    for name, filters in db.execute("SELECT name,filters FROM views ORDER BY name")]

    def save(self, name: str, filters: dict):
        if not isinstance(name, str) or not 0 < len(name.strip()) <= 60:
            raise ValueError("뷰 이름은 1~60자입니다.")
        if not isinstance(filters, dict) or not set(filters) <= VIEW_FILTERS or not all(
                isinstance(v, str) and len(v) <= 240 for v in filters.values()):
            raise ValueError("지원되는 조회 조건을 입력하세요.")
        filters = {key: value.strip() for key, value in filters.items() if value.strip()}
        try:
            bounds = {key: date.fromisoformat(filters[key]) for key in ("since", "until") if key in filters}
        except ValueError as error:
            raise ValueError("기간은 YYYY-MM-DD 형식을 사용하세요.") from error
        if bounds.get("since", date.min) > bounds.get("until", date.max):
            raise ValueError("시작 날짜는 종료 날짜보다 늦을 수 없습니다.")
        filters.update({key: value.isoformat() for key, value in bounds.items()})
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO views(name,filters) VALUES (?,?) ON CONFLICT(name) DO UPDATE "
                       "SET filters=excluded.filters,versions=NULL,summary=NULL",
                       (name, json.dumps(filters, ensure_ascii=False, sort_keys=True)))

    def show(self, name: str | None = None, threshold: int = 6, refresh: bool = False) -> dict:
        if type(threshold) is not int or threshold < 1:
            raise ValueError("갱신 임계값은 양의 정수여야 합니다.")
        with closing(sqlite3.connect(self.path)) as db, db:
            filters, previous, cached = {}, {}, None
            if name:
                row = db.execute("SELECT filters,versions,summary FROM views WHERE name=?", (name,)).fetchone()
                if row is None:
                    raise ValueError("저장 뷰를 찾을 수 없습니다.")
                filters, previous, cached = json.loads(row[0]), json.loads(row[1] or "{}"), row[2]
            selected = [doc for doc in self.store.approved_documents() if view_match(doc, filters)]
            selected.sort(key=lambda doc: doc["updated_at"], reverse=True)
            versions = {doc["id"]: str(doc["revision"]) + ":" + doc["hash"] for doc in selected}
            added = sum(previous.get(key) != version for key, version in versions.items())
            # 제외되거나 수정된 자료의 문구를 이전 요약에서 재사용하지 않는다.
            invalid = any(versions.get(key) != old for key, old in previous.items())
            if invalid and name:
                db.execute("UPDATE views SET summary=NULL WHERE name=?", (name,))
            needs_refresh = cached is None or invalid or added >= threshold
            summary = []
            if refresh or name is None:
                summary = [extract_summary(doc) for doc in selected[:20]]
                if name:
                    db.execute("UPDATE views SET versions=?,summary=? WHERE name=?",
                               (json.dumps(versions), "[]", name))
                needs_refresh = False
            elif not needs_refresh:
                summary = [extract_summary(doc) for doc in selected if doc["id"] in previous][:20]
            return {"name": name, "filters": filters, "count": len(selected), "changed": added,
                    "refresh": needs_refresh, "summary": summary,
                    "documents": [{key: doc[key] for key in ("id", "path", "title", "updated_at", "revision")}
                                  for doc in selected]}


def extract_summary(doc: dict) -> dict:
    lines = [line.strip() for line in doc["content"].splitlines() if line.strip() and not line.startswith(("#", "---"))]
    return {"id": doc["id"], "title": doc["title"], "text": " ".join(lines[:3])[:350],
            "source": doc["metadata"].get("source_location") or doc["path"], "revision": doc["revision"]}


def view_match(doc: dict, filters: dict) -> bool:
    metadata = doc.get("document_metadata", doc["metadata"])
    if "since" in filters or "until" in filters:
        updated = datetime.fromisoformat(doc["updated_at"].replace("Z", "+00:00"))
        day = updated.astimezone(SEOUL).date().isoformat()
    for key, value in filters.items():
        if key in ("tag", "entity"):
            if value not in (metadata.get("tags" if key == "tag" else "entities") or []):
                return False
        elif key == "since":
            if day < value:
                return False
        elif key == "until":
            if day > value:
                return False
        elif metadata.get(key) != value:
            return False
    return True


def classify(documents: list[dict], threshold: int = 3) -> list[dict]:
    if type(threshold) is not int or threshold < 2:
        raise ValueError("분류 제안은 서로 다른 자료가 2건 이상 필요합니다.")
    groups = defaultdict(dict)
    for doc in documents:
        data = doc["metadata"]
        if all(data.get(key) for key in ("source_type", "source_id", "category")):
            key = data["source_type"], data.get("type", "note")
            category = data["category"]
            if not isinstance(category, str):
                continue
            groups[key].setdefault(data["source_id"], set()).add(category)
    suggestions = []
    for (source, kind), rows in sorted(groups.items()):
        labels = set().union(*rows.values())
        if len(labels) == 1 and len(rows) >= threshold:
            suggestions.append({"source_type": source, "type": kind, "category": next(iter(labels)),
                                "examples": sorted(rows), "state": "proposal"})
    return suggestions


def review(root: Path, *, now: datetime | None = None, inactive_days=30, view_threshold=6) -> dict:
    from wiki_review import score
    from wiki_store import Store

    root = root.resolve(strict=True)
    now = now or datetime.now(timezone.utc)
    settings = review_settings(root)
    documents = Store(root, read_only=True).approved_documents()
    aliases = defaultdict(set)
    for doc in documents:
        metadata = doc.get("document_metadata", doc["metadata"])
        for name in (doc["title"], Path(doc["path"]).stem, *metadata.get("aliases", [])):
            aliases[name.casefold()].add(doc["id"])
    connected = set()
    missing_links = []
    hash_counts = Counter(doc["hash"] for doc in documents)
    per_project = defaultdict(list)
    metadata_missing = []
    for doc in documents:
        meta = doc["metadata"]
        if meta.get("project"):
            per_project[meta["project"]].append(doc["updated_at"])
        if not meta.get("source_id") or not meta.get("source_type"):
            metadata_missing.append(doc["id"])
        missing_links.extend(reference_problems(root, doc["path"]))
        for title in WIKILINKS.findall(doc["content"]):
            ids = aliases.get(Path(title).stem.casefold(), set()) - {doc["id"]}
            if len(ids) == 1:
                connected.update({doc["id"], *ids})
            elif not ids:
                missing_links.append({"file": doc["path"], "target": title})
    orphan = [doc["id"] for doc in documents if doc["id"] not in connected
              and not doc["metadata"].get("entities") and not doc["metadata"].get("project")]
    instructions = instruction_metrics(root / "AGENTS.md")
    invalid = reference_problems(root, "AGENTS.md")
    counts = {"metadata": len(metadata_missing), "duplicate": sum(n - 1 for n in hash_counts.values()),
              "links": len(missing_links), "orphan": len(orphan), "instructions": len(invalid)}
    unchecked = {"missing": "수집 예정 목록과 커넥터 관측이 필요합니다.",
                 "conflict": "주장과 원문을 대조하는 의미 검증이 필요합니다."}
    missing = missing_inputs(root, settings)
    if missing is not None:
        counts["missing"] = missing
        unchecked.pop("missing")
    runtime = root / ".wiki-runtime"
    if (runtime / "views.sqlite3").is_file() and not (runtime / "views.sqlite3").is_symlink():
        with closing(sqlite3.connect((runtime / "views.sqlite3").as_uri() + "?mode=ro", uri=True)) as db:
            saved = db.execute("SELECT filters,versions,summary FROM views").fetchall()
        stale = 0
        for filters, versions, summary in saved:
            previous = json.loads(versions or "{}")
            current = {doc["id"]: str(doc["revision"]) + ":" + doc["hash"] for doc in documents
                       if view_match(doc, json.loads(filters))}
            stale += (not summary or bool(set(previous) - set(current))
                      or sum(previous.get(k) != v for k, v in current.items()) >= view_threshold)
        counts["views"] = stale
    else:
        counts["views"] = 0
    projects = json.loads((root / "system/projects.json").read_text()).get("projects", {})
    active = [name for name, data in projects.items() if isinstance(data, dict) and data.get("status") == "active"]
    threshold = (now - timedelta(days=inactive_days)).date().isoformat()
    if active:
        counts["inactive"] = sum(max(per_project[name] + [projects[name].get("updated_at", "")])[:10] < threshold
                                 for name in active if per_project[name] or projects[name].get("updated_at"))
        if any(not per_project[name] and not projects[name].get("updated_at") for name in active):
            unchecked["inactive"] = "일부 진행 프로젝트의 기준 시각이 없습니다."
            counts.pop("inactive")
    else:
        counts["inactive"] = 0
    proposals = context_proposals(root, invalid, settings)
    return {**score({"counts": counts}), "counts": counts, "unchecked_details": unchecked,
            "not_applicable": [key for key, condition in (("views", not (runtime / "views.sqlite3").is_file()),
                                                          ("inactive", not active)) if condition],
            "instructions": instructions, "instruction_links": invalid, "missing_links": missing_links,
            "orphan_ids": orphan, "metadata_ids": metadata_missing, "proposals": proposals}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vault", type=Path, default=Path.cwd())
    parser.add_argument("action", choices=("review", "instructions"))
    parser.add_argument("--previous", type=Path)
    args = parser.parse_args()
    previous = json.loads(args.previous.read_text()) if args.previous else None
    data = (instruction_metrics(args.vault / "AGENTS.md", previous) if args.action == "instructions"
            else review(args.vault))
    print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
