"""현재 승인된 Vault 문서의 로컬 검색과 관계 탐색."""
from __future__ import annotations

import argparse
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import posixpath
import re
import sqlite3
import struct
from threading import Lock
from unicodedata import normalize
from urllib.parse import unquote, urlsplit

from search_setup import MODEL, load_embedding_model, load_sqlite_vec
from wiki_store import Store


MODES = ("exact", "keyword", "vector", "hybrid")
FILTERS = ("project", "domain", "type", "tag")
METADATA_FIELDS = (*FILTERS, "tags", "entities")
MAX_CHUNK = 1200
RRF_K = 60
HEADING = re.compile(r"^ {0,3}#{1,6}\s+(.+?)\s*#*\s*$")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
WIKI_LINK = re.compile(r"\[\[([^\n\]|]+)(?:\|[^\n\]]+)?\]\]")
MARKDOWN_LINK = re.compile(r"(?<!!)\[[^\n\]]*\]\(<?([^\n)>]+)>?\)")
MODEL_LIMITATION = "로컬 BGE-M3 임베딩을 사용할 수 없어 키워드 검색을 적용했습니다."
STORE_LIMITATION = "현재 승인 상태를 확인할 수 없어 문서를 제공하지 않습니다."


@dataclass(frozen=True)
class Chunk:
    document: str
    heading: str
    body: str
    start: int
    end: int


def folded(value):
    return normalize("NFKC", value).casefold()


def tokens(text):
    words = re.findall(r"[가-힣]+|[a-z0-9]+|[^\W\d_a-z가-힣]+", folded(text))
    for word in words:
        yield word
        if len(word) > 2 and re.fullmatch(r"[가-힣]+", word):
            yield from (word[pos:pos + 2] for pos in range(len(word) - 1))


def chunks_for(doc):
    entries = []
    pending = []
    heading = doc["title"]
    fence = None
    size = 0

    def flush():
        nonlocal size
        if pending:
            body = "\n".join(text for _, text in pending).strip()
            if body:
                entries.append(Chunk(doc["id"], heading, body, pending[0][0], pending[-1][0]))
            pending.clear()
        size = 0

    lines = doc["content"].splitlines()
    for number, line in enumerate(lines, 1):
        fence_marker = FENCE.match(line)
        if fence_marker:
            marker = fence_marker[1]
            if fence is None:
                fence = marker
            elif marker.startswith(fence) and not line[fence_marker.end():].strip():
                fence = None
        match = HEADING.match(line) if fence is None else None
        if match:
            flush()
            heading = match[1].strip()
        for offset in range(0, max(len(line), 1), MAX_CHUNK):
            part = line[offset:offset + MAX_CHUNK]
            if size + len(part) + 1 > MAX_CHUNK and pending:
                flush()
            pending.append((number, part))
            size += len(part) + 1
    flush()
    return entries or [Chunk(doc["id"], doc["title"], "", 1, 1)]


def filtered(doc, filters):
    for key, wanted in filters.items():
        value = doc["metadata"].get(key)
        if key == "tag":
            value = [*doc["metadata"].get("tags", []), doc["metadata"].get("tag")]
        values = value if isinstance(value, list) else [value]
        if not any(isinstance(value, str) and folded(value) in wanted for value in values):
            return False
    return True


def filter_values(filters):
    if filters is None:
        return {}
    if not isinstance(filters, dict) or any(key not in FILTERS for key in filters):
        raise ValueError("검색 필터는 project, domain, type, tag만 허용합니다.")
    result = {}
    for key, values in filters.items():
        values = values if isinstance(values, list) else [values]
        if not values or any(not isinstance(value, str) or not value.strip() for value in values):
            raise ValueError("검색 필터에 비어 있지 않은 문자열을 지정하세요.")
        result[key] = [folded(value.strip()) for value in values]
    return result


def exact_rank(query, chunks, docs):
    query = folded(query.strip())
    found = []
    for key, chunk in enumerate(chunks):
        doc = docs[chunk.document]
        title = folded(doc["title"])
        heading = folded(chunk.heading)
        path = folded(doc["path"])
        score = (
            16 * (query == title) + 12 * (query == heading) + 10 * (query == path)
            + 8 * (query in title) + 6 * (query in heading) + 4 * (query in path)
            + 2 * (query in folded(chunk.body))
        )
        if score:
            found.append((key, score))
    return [key for key, _ in sorted(found, key=lambda result: (-result[1], result[0]))]


def keyword_rank(query, chunks, docs):
    terms = list(dict.fromkeys(tokens(query)))[:64]
    if not terms:
        return []
    statement = " OR ".join(f'"{term}"' for term in terms)
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE VIRTUAL TABLE text_index USING fts5(title, heading, path, body)")
        db.executemany("INSERT INTO text_index(rowid, title, heading, path, body) VALUES (?, ?, ?, ?, ?)", (
            (key + 1, *(" ".join(tokens(field)) for field in
                        (docs[chunk.document]["title"], chunk.heading, docs[chunk.document]["path"], chunk.body)))
            for key, chunk in enumerate(chunks)
        ))
        return [rowid - 1 for (rowid,) in db.execute(
            """SELECT rowid FROM text_index WHERE text_index MATCH ?
               ORDER BY bm25(text_index, 7, 5, 3, 1), rowid""", (statement,)
        )]


def fuse(*rankings):
    scores = defaultdict(float)
    for rank, weight in rankings:
        for position, key in enumerate(rank, 1):
            scores[key] += weight / (RRF_K + position)
    return dict(sorted(scores.items(), key=lambda entry: (-entry[1], entry[0])))


def snippet(body, query):
    match = re.search(re.escape(query), body, re.IGNORECASE)
    if not match:
        terms = sorted(set(tokens(query)), key=len, reverse=True)
        match = re.search("|".join(map(re.escape, terms)), body, re.IGNORECASE) if terms else None
    start = max(0, match.start() - 64) if match else 0
    return ("…" if start else "") + body[start:start + 320].strip() + ("…" if start + 320 < len(body) else "")


def packed(vector):
    if len(vector) != 1024 or not all(math.isfinite(value) for value in vector):
        raise ValueError("BGE-M3 벡터에 유한한 1024개 값이 필요합니다.")
    if not 0.99 < sum(value * value for value in vector) < 1.01:
        raise ValueError("BGE-M3 벡터는 정규화되어야 합니다.")
    return struct.pack("<1024f", *vector)


class Search:
    def __init__(self, root: Path, *, vectors=True):
        self.root = Path(root).resolve(strict=True)
        self.vectors = vectors
        self.embedding = None
        self.model_lock = Lock()

    def _approved(self, limitations):
        docs = {}
        try:
            for doc in Store(self.root, read_only=True).approved_documents():
                fields = ("id", "path", "title", "content", "hash", "updated_at", "revision")
                if not isinstance(doc, dict) or any(not isinstance(doc.get(field), str) for field in fields):
                    raise ValueError("승인 문서 형식 오류")
                path = PurePosixPath(doc["path"])
                if path.is_absolute() or ".." in path.parts or "\\" in doc["path"]:
                    raise ValueError("승인 문서 경로 오류")
                absolute = self.root / path
                if not absolute.is_file() or not absolute.resolve().is_relative_to(self.root):
                    raise ValueError("승인 문서 경로 확인 실패")
                if doc["id"] in docs or not all(doc[field] for field in ("id", "revision", "hash", "path")):
                    raise ValueError("승인 문서 식별자 또는 버전 확인 실패")
                metadata = doc.get("metadata")
                if not isinstance(metadata, dict):
                    raise ValueError("승인 문서 메타데이터 형식 오류")
                public = {}
                for key in METADATA_FIELDS:
                    value = metadata.get(key)
                    if isinstance(value, list):
                        public[key] = [item for item in value if isinstance(item, str)]
                    elif isinstance(value, str):
                        public[key] = [value] if key in ("tags", "entities") else value
                docs[doc["id"]] = {**{field: doc[field] for field in fields}, "metadata": public}
        except (OSError, TypeError, ValueError, sqlite3.Error, RuntimeError):
            if STORE_LIMITATION not in limitations:
                limitations.append(STORE_LIMITATION)
            return {}
        return dict(sorted(docs.items()))

    def _same(self, docs, limitations):
        current = self._approved(limitations)
        same = {key for key, doc in docs.items() if doc == current.get(key)}
        if len(same) < len(docs) and STORE_LIMITATION not in limitations:
            limitations.append("검색 중 승인 상태나 버전이 바뀐 문서를 제외했습니다.")
        return same

    def _model(self):
        with self.model_lock:
            if self.embedding is None:
                model, snapshot = load_embedding_model()
                self.embedding = model, snapshot.name
            return self.embedding

    def _encode(self, texts):
        model, _ = self._model()
        with self.model_lock:
            vectors = model.encode(texts, normalize_embeddings=True)
        return [packed(vector) for vector in vectors]

    def _vectors(self, chunks, docs, limitations):
        if not chunks:
            return []
        _, revision = self._model()
        texts = [f"{docs[chunk.document]['title']}\n{chunk.heading}\n{chunk.body}" for chunk in chunks]
        keys = [hashlib.sha256(f"{MODEL}:{revision}:512\0{text}".encode()).hexdigest() for text in texts]
        pending = dict(zip(keys, texts))
        values = {}
        runtime = self.root / ".wiki-runtime"
        cache = runtime / "search.sqlite3"
        try:
            if runtime.is_symlink() or cache.is_symlink():
                raise OSError("색인 경로에 심볼릭 링크를 사용할 수 없습니다.")
            runtime.mkdir(mode=0o700, exist_ok=True)
            with closing(sqlite3.connect(cache)) as db, db:
                db.execute("CREATE TABLE IF NOT EXISTS embeddings (key TEXT PRIMARY KEY, vector BLOB NOT NULL)")
                for key in pending:
                    row = db.execute("SELECT vector FROM embeddings WHERE key = ?", (key,)).fetchone()
                    if row and isinstance(row[0], bytes) and len(row[0]) == 4096:
                        values[key] = row[0]
                for key in values:
                    del pending[key]
        except (OSError, sqlite3.Error):
            cache = None
            limitations.append("임베딩 캐시를 읽을 수 없어 이번 실행에서만 벡터를 계산했습니다.")
        new = {}
        key_list = list(pending)
        for position in range(0, len(key_list), 16):
            batch = key_list[position:position + 16]
            new.update(zip(batch, self._encode([pending[key] for key in batch]), strict=True))
        values.update(new)
        if cache is not None and new:
            try:
                with closing(sqlite3.connect(cache)) as db, db:
                    db.executemany("INSERT OR REPLACE INTO embeddings VALUES (?, ?)", new.items())
            except (OSError, sqlite3.Error):
                limitations.append("계산한 임베딩을 로컬 캐시에 저장하지 못했습니다.")
        return [values[key] for key in keys]

    def _vector_rank(self, query, chunks, docs, limitations):
        vectors = self._vectors(chunks, docs, limitations)
        if not vectors:
            return [], "none"
        target = self._encode([query])[0]
        with closing(sqlite3.connect(":memory:")) as db:
            try:
                load_sqlite_vec(db)
                db.execute("CREATE TABLE vectors (id INTEGER PRIMARY KEY, value BLOB)")
                db.executemany("INSERT INTO vectors VALUES (?, ?)", enumerate(vectors))
                return [rowid for (rowid,) in db.execute(
                    "SELECT id FROM vectors ORDER BY vec_distance_cosine(value, ?), id", (target,)
                )], "sqlite-vec"
            except (ImportError, AttributeError, OSError, sqlite3.Error):
                limitations.append("sqlite-vec을 사용할 수 없어 로컬 코사인 계산을 적용했습니다.")
        needle = struct.unpack("<1024f", target)
        similarity = [sum(a * b for a, b in zip(needle, struct.unpack("<1024f", value))) for value in vectors]
        return sorted(range(len(vectors)), key=lambda key: (-similarity[key], key)), "python-cosine"

    def query(self, query, mode="hybrid", filters=None, limit=10):
        if mode not in MODES:
            raise ValueError("검색 모드는 exact, keyword, vector, hybrid 중 하나여야 합니다.")
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("검색 결과 수는 1에서 100 사이의 정수여야 합니다.")
        if not isinstance(query, str) or not 0 < len(query.strip()) <= 2000:
            raise ValueError("검색어는 비어 있지 않은 2000자 이하 문자열이어야 합니다.")
        query = query.strip()
        filters = filter_values(filters)
        limitations = []
        if mode in ("vector", "hybrid") and not self.vectors:
            mode = "keyword"
            limitations.append("벡터 검색을 사용하지 않는 설정이므로 키워드 검색을 적용했습니다.")
        docs = {key: doc for key, doc in self._approved(limitations).items() if filtered(doc, filters)}
        chunks = [chunk for doc in docs.values() for chunk in chunks_for(doc)]
        exact = exact_rank(query, chunks, docs) if mode != "vector" else []
        keyword = []
        vector = []
        backend = None
        vector_ready = mode in ("vector", "hybrid")
        if vector_ready and chunks:
            try:
                vector, backend = self._vector_rank(query, chunks, docs, limitations)
            except Exception:
                vector_ready = False
                limitations.append(MODEL_LIMITATION)
                if mode == "vector":
                    exact = exact_rank(query, chunks, docs)
                    mode = "keyword"
        if mode in ("keyword", "hybrid") and chunks:
            try:
                keyword = keyword_rank(query, chunks, docs)
            except sqlite3.Error:
                limitations.append("FTS5를 사용할 수 없어 정확 일치 검색을 적용했습니다.")
                if not vector_ready:
                    mode = "exact"
        if mode == "hybrid" and not vector_ready:
            mode = "keyword"
        scores = fuse((exact, 2), (keyword, 1), (vector, 1))
        allowed = self._same(docs, limitations)
        results = []
        for position, score in scores.items():
            chunk = chunks[position]
            if chunk.document not in allowed:
                continue
            doc = docs[chunk.document]
            allowed.remove(chunk.document)
            citation = {key: doc[key] for key in ("id", "path", "hash", "revision")}
            citation.update(heading=chunk.heading, line_start=chunk.start, line_end=chunk.end)
            results.append({
                **{key: doc[key] for key in ("id", "path", "title", "metadata", "updated_at")},
                "heading": chunk.heading,
                "snippet": snippet(chunk.body, query), "score": score, "citation": citation,
            })
            if len(results) == limit:
                break
        return {"results": results, "mode": mode, "limitations": limitations, "vector_backend": backend}

    def rebuild(self):
        limitations = []
        docs = self._approved(limitations)
        chunks = [chunk for doc in docs.values() for chunk in chunks_for(doc)]
        embedded = set()
        if chunks and self.vectors:
            try:
                vectors = self._vectors(chunks, docs, limitations)
                if len(vectors) == len(chunks):
                    embedded = set(docs)
            except Exception:
                limitations.append(MODEL_LIMITATION)
        allowed = self._same(docs, limitations)
        return {
            "documents": len(allowed),
            "chunks": sum(chunk.document in allowed for chunk in chunks),
            "embedded": sum(chunk.document in embedded & allowed for chunk in chunks),
            "mode": "hybrid" if embedded & allowed else "keyword",
            "limitations": limitations,
        }

    def relationships(self, filters=None):
        filters = filter_values(filters)
        limitations = []
        docs = {key: doc for key, doc in self._approved(limitations).items() if filtered(doc, filters)}
        names = defaultdict(set)
        entities = defaultdict(set)
        for key, doc in docs.items():
            for name in (doc["path"], PurePosixPath(doc["path"]).stem, doc["title"]):
                names[folded(name)].add(key)
            for entity in doc["metadata"].get("entities", []):
                if entity.strip():
                    entities[entity.strip()].add(key)
        edges = set()
        for key, doc in docs.items():
            for match in (*WIKI_LINK.findall(doc["content"]), *MARKDOWN_LINK.findall(doc["content"])):
                try:
                    locator = urlsplit(match.strip())
                except ValueError:
                    continue
                if locator.scheme or locator.netloc or not locator.path:
                    continue
                path = unquote(locator.path)
                if path.startswith("/"):
                    continue
                relative = posixpath.normpath(posixpath.join(posixpath.dirname(doc["path"]), path))
                targets = names.get(folded(relative)) or names.get(folded(path))
                if targets and len(targets) == 1 and key not in targets:
                    edges.add((key, next(iter(targets)), "link", ""))
        for entity, members in entities.items():
            ordered = sorted(members)
            for position, source in enumerate(ordered):
                for target in ordered[position + 1:]:
                    edges.add((source, target, "entity", entity))
        allowed = self._same(docs, limitations)
        return {
            "nodes": [{key: doc[key] for key in ("id", "path", "title")} for doc in docs.values()
                      if doc["id"] in allowed],
            "edges": [{"source": source, "target": target, "kind": kind, "label": label}
                      for source, target, kind, label in sorted(edges) if source in allowed and target in allowed],
            "limitations": limitations,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Vault 루트")
    commands = parser.add_subparsers(dest="command", required=True)
    query = commands.add_parser("query", help="현재 승인 문서를 검색한다.")
    query.add_argument("text")
    query.add_argument("--mode", choices=MODES, default="hybrid")
    query.add_argument("--limit", type=int, default=10)
    graph = commands.add_parser("relationships", help="현재 승인 문서의 관계를 조회한다.")
    commands.add_parser("rebuild", help="현재 승인 문서의 벡터 색인을 갱신한다.")
    for command in (query, graph):
        for field in FILTERS:
            command.add_argument(f"--{field}", action="append")
    args = parser.parse_args()
    filters = {field: values for field in FILTERS if (values := getattr(args, field, None)) is not None}
    try:
        search = Search(args.root)
        if args.command == "query":
            result = search.query(args.text, args.mode, filters, args.limit)
        elif args.command == "relationships":
            result = search.relationships(filters)
        else:
            result = search.rebuild()
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
