"""Check AAPF v3 outbox evidence before proposing a Wiki destination."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat

from wiki_local import regular, subdir


INBOX = ("llm_wiki_project", "raw", "inbox")
BATCH = re.compile(r"(project|knowledge)-[a-f0-9]{32}")
PROJECT = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
KINDS = {
    "project": {"design", "decision", "experiment", "incident", "release", "operations", "handoff"},
    "knowledge": {"source", "research", "question", "answer", "analysis", "method", "lesson", "dataset"},
}


def read_bounded(path: Path, limit: int) -> bytes:
    if os.name == "posix":
        with regular(path) as stream:
            data = stream.read(limit + 1)
    elif os.name == "nt":
        # Only the local read-only preflight runs on Windows. Store remains POSIX-only.
        before = path.lstat()
        if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or
                before.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError("AAPF 근거는 실제 일반 파일이어야 합니다.")
        with path.open("rb") as stream:
            data = stream.read(limit + 1)
            after = os.fstat(stream.fileno())
        if not os.path.samestat(before, after) or not os.path.samestat(after, path.lstat()):
            raise ValueError("AAPF 근거를 읽는 도중 파일이 변경됐습니다.")
    else:
        raise ValueError("지원되지 않는 파일 시스템입니다.")
    if len(data) > limit:
        raise ValueError("AAPF 근거 파일 크기 한도를 초과했습니다.")
    return data


def unique_fields(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("AAPF 근거에 중복 JSON 필드가 있습니다.")
    return result


def parse(data):
    try:
        item = json.loads(data.decode("utf-8"), object_pairs_hook=unique_fields)
    except RecursionError as error:
        raise ValueError("AAPF 근거의 JSON이 지나치게 깊습니다.") from error
    if not isinstance(item, dict):
        raise ValueError("AAPF 근거는 JSON 객체여야 합니다.")
    return item


def card_type(data: bytes, source: dict, kind: str, batch: str) -> str:
    """Match wiki.py select()'s canonical envelope and revision-independent batch ID."""
    title, _, rest = data.decode("utf-8").partition("\n\n")
    label = title.removeprefix(f"# {kind} / ")
    if label == title or label not in KINDS[kind] or "\0" in rest:
        raise ValueError("AAPF 본문 분류가 배치와 일치하지 않습니다.")
    header = f"- locator {source['locator']}\n- revision {source['revision']}\n- evidence "
    if not rest.startswith(header):
        raise ValueError("AAPF 출처와 리비전이 매니페스트와 일치하지 않습니다.")
    evidence, _, rest = rest[len(header):].partition("\n- value ")
    value, _, body = rest.partition("\n\n")
    if not all(s.strip() for s in (value, evidence, body)):
        raise ValueError("AAPF 검증 근거, 활용 목적과 본문이 필요합니다.")
    identity = [kind, source["locator"], body.strip().replace("\r\n", "\n"), evidence, value]
    digest = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
    if batch != f"{kind}-{digest[:32]}":
        raise ValueError("AAPF 배치 식별자가 카드 내용과 일치하지 않습니다.")
    return label


def metadata(root: Path, relative: str, expected_hash: str | None, *, allow_incomplete=False):
    """Return verified evidence for reserved outbox paths. Leave other RAW imports alone."""
    path = PurePosixPath(relative)
    parts = path.parts
    if len(parts) < 5 or parts[:3] != INBOX:
        return {}
    match = BATCH.fullmatch(parts[4])
    if match is None:
        return {}
    kind = match.group(1)
    slug, batch = parts[3:5]
    if (len(parts) != 6 or str(path) != relative or not PROJECT.fullmatch(slug)
            or path.name != kind + ".md"):
        raise ValueError("AAPF 접수 경로가 올바르지 않습니다.")
    folder = subdir(root, *parts[:-1])
    system = subdir(root, "system")
    if os.name == "nt" and any(
        d.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
        for d in (system, folder, *folder.parents) if d.is_relative_to(root)
    ):
        raise ValueError("AAPF 접수 경로에 재분석 지점이 있습니다.")
    manifest = folder / "manifest.json"
    if allow_incomplete and not os.path.lexists(manifest):
        return None
    if {p.name for p in folder.iterdir()} != {path.name, manifest.name}:
        raise ValueError("AAPF 배치에는 원문 한 건과 매니페스트가 필요합니다.")
    roles = parse(read_bounded(system / "projects.json", 1024 * 1024)).get("projects")
    if not isinstance(roles, dict) or roles.get(slug) != "Contributor":
        raise ValueError("등록된 Contributor의 AAPF 배치만 접수합니다.")
    raw = read_bounded(manifest, 512 * 1024)
    data = parse(raw)
    source = data.get("source")
    if (type(data.get("schema_version")) is not int or data["schema_version"] != 1
            or data.get("batch_id") != batch or data.get("project") != slug
            or not isinstance(source, dict) or any(
                not isinstance(source.get(k), str) or not source[k].strip() for k in ("locator", "revision")
            )):
        raise ValueError("AAPF 매니페스트의 버전, 배치, 프로젝트 또는 출처가 잘못됐습니다.")
    payload = read_bounded(folder / path.name, 128 * 1024)
    actual = hashlib.sha256(payload).hexdigest()
    if ((expected_hash is not None and actual != expected_hash)
            or data.get("files") != {path.name: actual}):
        raise ValueError("AAPF 매니페스트와 원문 해시가 일치하지 않습니다.")
    label = card_type(payload, source, kind, batch)
    return {
        "project": slug, "aapf_batch": batch, "aapf_kind": kind, "type": label,
        "source_location": source["locator"], "aapf_revision": source["revision"],
        "aapf_manifest_hash": hashlib.sha256(raw).hexdigest(),
    }


def proposal_target(verified: dict) -> str:
    """Caller passes fresh verified metadata, never caller-provided attributes."""
    project, batch = verified["project"], verified["aapf_batch"]
    if verified["aapf_kind"] == "project":
        return f"llm_wiki_project/project/{project}/records/{batch}.md"
    return f"llm_wiki_project/wiki/shared/{project}-{batch}.md"
