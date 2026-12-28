"""이미 권한이 확인된 연결 도구의 JSON 내보내기를 로컬 접수 대기열에 추가한다."""
from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sqlite3
import sys
from uuid import UUID

from wiki_intake import Intake, MAX_BYTES, RAW, SOURCES, raw_file


MAX_RECORDS = 1000
MAX_EXPORT_BYTES = 4 * 1024 * 1024
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,255}")
CURSOR = re.compile(r"[A-Za-z0-9_.~:+/=-]{1,1024}")
REPOSITORY = re.compile(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}")
LANGUAGE = re.compile(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8}){0,3}")
SCOPES = {
    "gmail": ("mailbox", "label_id", "start_ms", "end_ms"),
    "drive": ("folder_id",),
    "github": ("repository", "path_prefix"),
    "notion": ("page_id",),
    "zotero": ("library_type", "library_id", "collection_key"),
    "youtube": ("video_id", "language"),
    "pdf": ("document_id", "page_start", "page_end"),
    "local": (),
}
RECORDS = {
    "gmail": ("mailbox", "message_id", "history_id", "label_ids", "internal_date_ms"),
    "drive": ("file_id", "version", "parents"),
    "github": ("repository", "repo_path", "blob_sha"),
    "notion": ("page_id", "last_edited_time"),
    "zotero": ("library_type", "library_id", "item_key", "version", "collections"),
    "youtube": ("video_id", "language", "caption_id", "etag"),
    "pdf": ("document_id", "page_start", "page_end", "sha256"),
    "local": ("sha256",),
}


def check_keys(value, fields, message):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise ValueError(message)


def validate_text(value, pattern, label):
    if not isinstance(value, str) or pattern.fullmatch(value) is None:
        raise ValueError(f"{label} 형식이 잘못됐습니다.")
    return value


def identifier(value):
    return validate_text(value, IDENTIFIER, "공급자 식별자")


def decimal(value, label):
    if type(value) is int:
        value = str(value)
    return validate_text(value, re.compile(r"(?:0|[1-9][0-9]{0,19})"), label)


def integer(value, label, minimum=1):
    if type(value) is not int or value < minimum:
        raise ValueError(f"{label} 값이 잘못됐습니다.")
    return value


def checked_cursor(value):
    return None if value is None else validate_text(value, CURSOR, "페이지 커서")


def relative_path(value, *, allow_root=False):
    if not isinstance(value, str) or not 0 < len(value) <= 768:
        raise ValueError("정규화된 상대 경로가 필요합니다.")
    path = PurePosixPath(value)
    if (path.is_absolute() or (".." in path.parts) or str(path) != value
            or (not allow_root and value == ".") or "\\" in value or any(ord(ch) < 32 for ch in value)):
        raise ValueError("정규화된 상대 경로가 필요합니다.")
    return path


def raw_base(value):
    base = relative_path(value)
    if not any(base.is_relative_to(raw) for raw in RAW):
        raise ValueError("미러 루트는 Vault의 raw 영역이어야 합니다.")
    return base


def notion_id(value):
    value = validate_text(value, re.compile(r"[0-9a-fA-F-]{32,36}"), "Notion 페이지 ID")
    try:
        return str(UUID(value))
    except ValueError as error:
        raise ValueError("Notion 페이지 ID 형식이 잘못됐습니다.") from error


def video_id(value):
    return validate_text(value, re.compile(r"[A-Za-z0-9_-]{11}"), "YouTube 영상 ID")


def library_kind(value):
    if not isinstance(value, str) or value not in ("user", "group"):
        raise ValueError("Zotero 라이브러리 종류는 user 또는 group이어야 합니다.")
    return value


def zotero_key(value):
    return validate_text(value, re.compile(r"[A-Z0-9]{8}"), "Zotero 키")


def timestamps(start, end, label, minimum=1):
    start = integer(start, label, minimum)
    end = integer(end, label, minimum)
    if end < start:
        raise ValueError(f"{label}의 시작과 끝을 확인하세요.")
    return start, end


def normalize_scope(source, value):
    if not isinstance(source, str) or source not in SOURCES:
        raise ValueError("지원하는 공급자 출처를 지정하세요.")
    check_keys(value, (*SCOPES[source], "mirror_root"), "공급자에 맞는 승인 범위 필드만 지정하세요.")
    scope = {"mirror_root": str(raw_base(value["mirror_root"]))}
    if source == "gmail":
        start, end = timestamps(value["start_ms"], value["end_ms"], "Gmail 기간", 0)
        if start == end:
            raise ValueError("Gmail 기간은 끝이 시작보다 늦어야 합니다.")
        scope.update(mailbox=identifier(value["mailbox"]), label_id=identifier(value["label_id"]),
                     start_ms=start, end_ms=end)
    elif source == "drive":
        scope["folder_id"] = identifier(value["folder_id"])
    elif source == "github":
        scope.update(repository=validate_text(value["repository"], REPOSITORY, "GitHub 저장소").lower(),
                     path_prefix=str(relative_path(value["path_prefix"], allow_root=True)))
    elif source == "notion":
        scope["page_id"] = notion_id(value["page_id"])
    elif source == "zotero":
        scope.update(library_type=library_kind(value["library_type"]),
                     library_id=decimal(value["library_id"], "Zotero 라이브러리 ID"),
                     collection_key=zotero_key(value["collection_key"]))
    elif source == "youtube":
        scope.update(video_id=video_id(value["video_id"]),
                     language=validate_text(value["language"], LANGUAGE, "자막 언어").lower())
    elif source == "pdf":
        start, end = timestamps(value["page_start"], value["page_end"], "PDF 페이지")
        scope.update(document_id=identifier(value["document_id"]), page_start=start, page_end=end)
    return scope


def scope_key(source, scope):
    """기존 Intake 설정에서 사용할 범위의 정규 JSON 문자열."""
    return json.dumps(normalize_scope(source, scope), ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def contains(value, expected, parser):
    if not isinstance(value, list) or len(value) > 100:
        raise ValueError("공급자 소속 목록 형식이 잘못됐습니다.")
    return expected in {parser(item) for item in value}


def require_scope(condition):
    if not condition:
        raise ValueError("승인된 공급자 범위를 벗어난 항목입니다.")


def file_bytes(root, path):
    with raw_file(root, str(path)).open("rb") as stream:
        content = stream.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise ValueError("미러 원본 크기 제한을 초과했습니다.")
    return content


def normalize_item(root, source, scope, item):
    check_keys(item, (*RECORDS[source], "path"), "공급자별 접수 필드만 사용할 수 있습니다.")
    path = relative_path(item["path"])
    base = PurePosixPath(scope["mirror_root"])
    require_scope(path != base and path.is_relative_to(base))
    data = {"path": str(path)}
    if source == "gmail":
        message = identifier(item["message_id"])
        received = int(decimal(item["internal_date_ms"], "Gmail 수신 시각"))
        require_scope(identifier(item["mailbox"]) == scope["mailbox"]
                      and contains(item["label_ids"], scope["label_id"], identifier)
                      and scope["start_ms"] <= received < scope["end_ms"])
        stable = f'{scope["mailbox"]}:{message}'
        revision = decimal(item["history_id"], "Gmail 변경 이력 ID")
    elif source == "drive":
        require_scope(contains(item["parents"], scope["folder_id"], identifier))
        stable = identifier(item["file_id"])
        revision = decimal(item["version"], "Drive 파일 버전")
    elif source == "github":
        repository = validate_text(item["repository"], REPOSITORY, "GitHub 저장소").lower()
        repo_path = relative_path(item["repo_path"])
        require_scope(repository == scope["repository"] and repo_path.is_relative_to(scope["path_prefix"]))
        stable = f"{repository}:{repo_path}"
        revision = validate_text(item["blob_sha"], re.compile(r"[a-f0-9]{40}|[a-f0-9]{64}"), "GitHub blob SHA")
        content = file_bytes(root, path)
        blob = f"blob {len(content)}\0".encode() + content
        hash_blob = hashlib.sha1 if len(revision) == 40 else hashlib.sha256
        if hash_blob(blob).hexdigest() != revision:
            raise ValueError("GitHub blob과 로컬 미러의 바이트가 일치하지 않습니다.")
        data["expected_hash"] = hashlib.sha256(content).hexdigest()
    elif source == "notion":
        stable = notion_id(item["page_id"])
        require_scope(stable == scope["page_id"])
        edited = item["last_edited_time"]
        if not isinstance(edited, str) or len(edited) > 40:
            raise ValueError("Notion의 마지막 편집 시각이 필요합니다.")
        try:
            timestamp = datetime.fromisoformat(edited.removesuffix("Z") + ("+00:00" if edited.endswith("Z") else ""))
            if timestamp.utcoffset() is None or "T" not in edited:
                raise ValueError
            revision = timestamp.astimezone(timezone.utc).isoformat(timespec="microseconds")
        except (ValueError, OverflowError) as error:
            raise ValueError("Notion의 시간대가 포함된 마지막 편집 시각이 필요합니다.") from error
    elif source == "zotero":
        kind = library_kind(item["library_type"])
        library = decimal(item["library_id"], "Zotero 라이브러리 ID")
        require_scope(kind == scope["library_type"] and library == scope["library_id"]
                      and contains(item["collections"], scope["collection_key"], zotero_key))
        stable = f"{kind}:{library}:{zotero_key(item['item_key'])}"
        revision = decimal(item["version"], "Zotero 항목 버전")
    elif source == "youtube":
        video = video_id(item["video_id"])
        language = validate_text(item["language"], LANGUAGE, "자막 언어").lower()
        require_scope(video == scope["video_id"] and language == scope["language"])
        caption = validate_text(item["caption_id"], re.compile(r"[A-Za-z0-9_-]{1,512}"), "YouTube 자막 ID")
        stable = f"{video}:{language}:{caption}"
        etag = item["etag"]
        if not isinstance(etag, str):
            raise ValueError("YouTube 자막 ETag가 필요합니다.")
        revision = validate_text(etag.strip('"'), CURSOR, "YouTube 자막 ETag")
    else:
        if source == "pdf":
            document = identifier(item["document_id"])
            start, end = timestamps(item["page_start"], item["page_end"], "PDF 페이지")
            require_scope(document == scope["document_id"] and scope["page_start"] <= start <= end <= scope["page_end"]
                          and path.suffix.lower() == ".pdf")
            stable = f"{document}:{start}-{end}"
            data.update(page_start=start, page_end=end)
        else:
            stable = str(path)
        revision = validate_text(item["sha256"], re.compile(r"[a-f0-9]{64}"), "미러 원본 SHA-256")
        if hashlib.sha256(file_bytes(root, path)).hexdigest() != revision:
            raise ValueError("파일 해시와 로컬 미러의 바이트가 일치하지 않습니다.")
        data["expected_hash"] = revision
    if "expected_hash" not in data:
        raw_file(root, str(path))
    return data | {"id": stable, "revision": revision, "source_location": stable}


def receive_export(intake, source, expected_scope, export):
    """승인 범위와 연속 페이지를 검증한 뒤 한 번의 접수로 커서를 갱신한다."""
    scope = normalize_scope(source, expected_scope)
    check_keys(export, ("scope", "previous", "cursor", "complete", "pages"), "연결 도구 내보내기 형식이 잘못됐습니다.")
    require_scope(scope == normalize_scope(source, export["scope"]))
    previous = checked_cursor(export["previous"])
    cursor = checked_cursor(export["cursor"])
    if previous is not None and cursor is None:
        raise ValueError("기존 수집 커서를 지우지 않고 새 체크포인트를 지정하세요.")
    pages = export["pages"]
    if export["complete"] is not True or not isinstance(pages, list) or not 1 <= len(pages) <= MAX_RECORDS:
        raise ValueError("완료된 전체 페이지를 내보내야 합니다.")
    token = None
    seen = set()
    records = []
    for index, page in enumerate(pages):
        check_keys(page, ("token", "next", "items"), "페이지에 token, next, items만 포함하세요.")
        if checked_cursor(page["token"]) != token:
            raise ValueError("누락되거나 순서가 바뀐 페이지가 있습니다.")
        token = checked_cursor(page["next"])
        if (token is None) != (index == len(pages) - 1) or token in seen:
            raise ValueError("내보내기 페이지가 끝나지 않았거나 페이지 커서가 반복됐습니다.")
        seen.add(token)
        if not isinstance(page["items"], list) or len(records) + len(page["items"]) > MAX_RECORDS:
            raise ValueError("한 번에 최대 1000개 항목까지 접수할 수 있습니다.")
        records.extend(page["items"])
    key = scope_key(source, scope)
    with closing(intake.connect()) as db:
        state = db.execute("SELECT enabled,cursor,item_limit FROM source WHERE name=? AND scope=?", (source, key)).fetchone()
    if state is None or not state["enabled"]:
        raise ValueError("운영자가 활성화한 공급자 범위만 접수할 수 있습니다.")
    if state["cursor"] != previous or len(records) > state["item_limit"]:
        raise ValueError("수집 커서가 최신 상태와 다르거나 승인 한도를 초과했습니다.")
    normalized = {}
    for item in records:
        row = normalize_item(intake.root, source, scope, item)
        if row["id"] in normalized and normalized[row["id"]] != row:
            raise ValueError("같은 항목에 서로 다른 버전 또는 미러 경로가 있습니다.")
        normalized[row["id"]] = row
    received = intake.receive(source, key, list(normalized.values()), previous, cursor, complete=True, validated_export=True)
    return {
        "received": received,
        "complete": True,
        "mode": "local" if source in ("local", "pdf") else "connector-export",
        "connection": "local" if source in ("local", "pdf") else "not_connected",
    }


def unique_json_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("JSON에 같은 필드가 여러 번 나타납니다.")
        value[key] = item
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vault", type=Path, default=Path.cwd(), help="Vault 루트")
    parser.add_argument("source", choices=sorted(SOURCES))
    parser.add_argument("--scope", required=True, help="Intake에서 활성화한 승인 범위 JSON")
    args = parser.parse_args()
    try:
        scope = json.loads(args.scope, object_pairs_hook=unique_json_object)
        payload = sys.stdin.buffer.read(MAX_EXPORT_BYTES + 1)
        if len(payload) > MAX_EXPORT_BYTES:
            raise ValueError("내보내기 JSON이 4 MiB를 초과했습니다.")
        export = json.loads(payload, object_pairs_hook=unique_json_object)
        result = receive_export(Intake(args.vault), args.source, scope, export)
    except (OSError, ValueError, sqlite3.Error) as error:
        print(f"접수 실패: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
