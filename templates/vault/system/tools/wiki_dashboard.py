"""승인 운영자와 로컬 Vault용 대시보드를 연결한다."""
from __future__ import annotations

import argparse
from datetime import datetime
from getpass import getpass
from http import HTTPStatus
from http.cookies import SimpleCookie, CookieError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import secrets
import sqlite3
import sys
import threading
import time
from urllib.parse import parse_qs, urlsplit

from wiki_intake import Intake, fingerprint, raw_file
from wiki_operations import Views, classify, review
from wiki_profile import read_profile, update_profile, personal_registered
from wiki_store import Store


ASSETS = Path(__file__).resolve().parent / "dashboard"
PUBLIC = {"/": ("index.html", "text/html"), "/dashboard.css": ("dashboard.css", "text/css"),
          "/dashboard.js": ("dashboard.js", "text/javascript")}
SESSION_SECONDS = 3600
COMMIT = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")


def approval_action(store: Store, payload: dict) -> dict:
    required = ("id", "decision", "comment", "revision")
    if any(not isinstance(payload.get(key), str) or not payload[key].strip() for key in required):
        raise ValueError("후보, 결정, 작성한 코멘트와 검토 버전이 필요합니다.")
    return store.decide(payload["id"], payload["decision"], payload["comment"], payload["revision"])


def report_time(value):
    if not isinstance(value, str):
        return False
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).utcoffset() is not None
    except ValueError:
        return False


def schedule_report_rows(report: Path | None) -> list[dict]:
    if report is None or report.is_symlink() or not report.is_file():
        return []
    if report.stat().st_size > 2 * 1024 * 1024:
        raise ValueError("Framework 예약 보고서가 크기 제한을 초과했습니다.")
    raw = json.loads(report.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not isinstance(raw.get("records"), list):
        raise ValueError("Framework 예약 보고서는 records 배열을 포함해야 합니다.")
    fields = ("schedule_type", "scheduled_at", "completed_at", "status", "execution_environment",
              "source_commit", "result_commit")
    rows = []
    observations = raw.get("cloud_observations", [])
    if not isinstance(observations, list):
        raise ValueError("Framework 클라우드 관측 기록은 배열이어야 합니다.")
    for row in raw["records"][:1000] + observations[:40]:
        if not isinstance(row, dict) or row.get("project_id") != "llm-wiki-framework":
            continue
        if (row.get("schedule_type") not in ("daily", "weekly", "monthly", "trial")
                or row.get("status") not in ("completed", "failed", "running", "waiting")
                or row.get("execution_environment") not in ("local", "github-actions", "chatgpt-cloud")
                or not report_time(row.get("scheduled_at"))):
            continue
        completed = row.get("completed_at")
        source, result = row.get("source_commit"), row.get("result_commit")
        if (completed is not None and not report_time(completed)
                or not isinstance(source, str) or not COMMIT.fullmatch(source)
                or result is not None and (not isinstance(result, str) or not COMMIT.fullmatch(result))):
            continue
        rows.append({key: row.get(key) for key in fields})
    return rows


def make_server(root: Path, port: int, operator_password: str, *, vectors: bool = False,
                framework_report: Path | None = None) -> ThreadingHTTPServer:
    if len(operator_password) < 12:
        raise ValueError("운영자 암호는 12자 이상이어야 합니다.")
    root = root.resolve(strict=True)
    store = Store(root)
    intake = Intake(root)
    views = Views(root)
    sessions: dict[str, tuple[str, float]] = {}
    login_lock = threading.Lock()
    last_failure = 0.0
    search_engine = None

    def search():
        nonlocal search_engine
        if search_engine is None:
            from wiki_search import Search
            search_engine = Search(root, **({} if vectors else {"vectors": False}))
        return search_engine

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def respond(self, status, content, mime="application/json", cookie=None):
            data = (json.dumps(content, ensure_ascii=False).encode() if mime == "application/json" else content)
            self.send_response(status)
            self.send_header("Content-Type", f"{mime}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()
            self.wfile.write(data)

        def failure(self, status: HTTPStatus, message: str):
            self.respond(status, {"error": message})

        def local(self) -> bool:
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                self.failure(HTTPStatus.FORBIDDEN, "로컬 접속만 허용합니다.")
                return False
            return True

        def session(self):
            try:
                cookie = SimpleCookie(self.headers.get("Cookie", ""))
                token = cookie["operator"].value if "operator" in cookie else ""
            except CookieError:
                return None
            with login_lock:
                session = sessions.get(token)
                if session and session[1] > time.monotonic():
                    return session[0]
                sessions.pop(token, None)
                return None

        def parameters(self):
            if self.headers.get_content_type() != "application/json":
                raise ValueError("JSON 본문이 필요합니다.")
            size = int(self.headers.get("Content-Length", "0"))
            if not 1 <= size <= 65536:
                raise ValueError("본문 크기가 허용 범위를 벗어났습니다.")
            value = json.loads(self.rfile.read(size))
            if not isinstance(value, dict):
                raise ValueError("요청 본문은 JSON 객체여야 합니다.")
            return value

        def do_GET(self):
            if not self.local():
                return
            url = urlsplit(self.path)
            if url.path in PUBLIC:
                asset, mime = PUBLIC[url.path]
                self.respond(HTTPStatus.OK, (ASSETS / asset).read_bytes(), mime)
                return
            csrf = self.session()
            if not csrf:
                self.failure(HTTPStatus.UNAUTHORIZED, "운영자 로그인이 필요합니다.")
                return
            try:
                data = self.read_route(url, csrf)
                self.respond(HTTPStatus.OK, data)
            except (ValueError, TypeError, KeyError, OSError, sqlite3.Error) as error:
                self.failure(HTTPStatus.BAD_REQUEST, str(error))

        def read_route(self, url, csrf):
            query = {key: values[0] for key, values in parse_qs(url.query).items()}
            path = url.path
            if path == "/api/session":
                return {"csrf": csrf}
            if path == "/api/home":
                candidates = store.candidates()
                approved = store.approved_documents()
                observed = intake.state()
                try:
                    schedules = sorted(schedule_report_rows(framework_report), key=lambda row: row["scheduled_at"], reverse=True)
                except (ValueError, OSError):
                    schedules = []
                recent = sorted(approved, key=lambda row: row["updated_at"], reverse=True)[:5]
                return {"approved": len(approved), "candidates": len(candidates),
                        "sources": len({candidate["source"] for candidate in candidates}),
                        "pending": sum(c["status"] in {"pending", "held", "hold", "changes_requested", "request_changes"}
                                       for c in candidates),
                        "failed": len(observed["failed"]),
                        "recent": [{key: doc[key] for key in ("id", "path", "title", "updated_at")} for doc in recent],
                        "health": review(root)["score"], "schedule": schedules[0]["status"] if schedules else None}
            if path == "/api/candidates":
                return {"candidates": store.candidates()}
            if path == "/api/candidate":
                data = store.candidate(query["id"])
                if data["source"] != data["target"] and data["status"] not in {"stale", "revoked"}:
                    try:
                        source = raw_file(root, data["source"])
                        if source.suffix.lower() in {".txt", ".md"} and fingerprint(source) == data["source_hash"]:
                            with source.open(encoding="utf-8") as stream:
                                data["source_preview"] = stream.read(24000)
                    except (ValueError, OSError, UnicodeError):
                        data["source_preview"] = None
                return data
            if path == "/api/search":
                filters = {key: query[key] for key in ("project", "domain", "type", "tag") if query.get(key)}
                return search().query(query["q"], query.get("mode", "hybrid"), filters, 20)
            if path == "/api/documents":
                name = query.get("view")
                result = views.show(name)
                if name and result["refresh"]:
                    result = views.show(name, refresh=True)
                return {"definitions": views.definitions(), **result}
            if path == "/api/document":
                document = next((doc for doc in store.approved_documents() if doc["id"] == query["id"]), None)
                if document is None:
                    raise ValueError("현재 승인된 문서를 찾을 수 없습니다.")
                return document
            if path == "/api/graph":
                filters = {key: query[key] for key in ("project", "entity") if query.get(key)}
                return search().relationships(filters)
            if path == "/api/projects":
                documents = store.approved_documents()
                projects = json.loads((root / "system/projects.json").read_text())["projects"]
                return {name: {"configuration": value,
                               "documents": [{key: doc[key] for key in ("id", "title", "path", "updated_at")}
                                             for doc in documents if doc["metadata"].get("project") == name]}
                        for name, value in projects.items()}
            if path == "/api/collection":
                return intake.state()
            if path == "/api/qa":
                return review(root)
            if path == "/api/automation":
                rows = sorted(schedule_report_rows(framework_report), key=lambda row: row["scheduled_at"], reverse=True)
                return {"history": rows[:50], "status": "선택한 공개 Framework 예약 기록" if rows
                        else "이 Vault의 연결된 예약 실행 기록이 관측되지 않았습니다."}
            if path == "/api/settings":
                return {"vault_version": (root / "system/wiki-version.txt").read_text().strip(),
                        "vectors_requested": vectors, "classification_proposals": classify(store.approved_documents()),
                        "personal_registered":personal_registered(root),
                        "operator":({"profile":{},"status":"legacy-read-only"} if personal_registered(root) else read_profile(root))}
            raise ValueError("지원하는 조회 경로가 아닙니다.")

        def do_POST(self):
            nonlocal last_failure
            if not self.local():
                return
            if self.headers.get("Origin") != f"http://127.0.0.1:{self.server.server_port}":
                self.failure(HTTPStatus.FORBIDDEN, "같은 로컬 대시보드에서 실행하세요.")
                return
            try:
                payload = self.parameters()
                if self.path == "/api/login":
                    with login_lock:
                        now = time.monotonic()
                        if now - last_failure < 2:
                            self.failure(HTTPStatus.TOO_MANY_REQUESTS, "잠시 후 다시 시도하세요.")
                            return
                        password = payload.get("password", "")
                        if not isinstance(password, str) or not secrets.compare_digest(
                                password.encode(), operator_password.encode()):
                            last_failure = now
                            self.failure(HTTPStatus.UNAUTHORIZED, "운영자 암호를 확인하세요.")
                            return
                        token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
                        sessions.clear()
                        sessions[token] = csrf, now + SESSION_SECONDS
                    self.respond(HTTPStatus.OK, {"csrf": csrf},
                                 cookie=f"operator={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={SESSION_SECONDS}")
                    return
                csrf = self.session()
                if not csrf or not secrets.compare_digest(csrf.encode(), self.headers.get("X-Wiki-CSRF", "").encode()):
                    self.failure(HTTPStatus.FORBIDDEN, "운영자 세션을 확인하세요.")
                    return
                if self.path == "/api/decision":
                    result = approval_action(store, payload)
                elif self.path == "/api/comment":
                    if any(not isinstance(payload.get(key), str) or not payload[key].strip()
                           for key in ("id", "comment", "revision")):
                        raise ValueError("후보, 검토 버전과 직접 작성한 코멘트가 필요합니다.")
                    result = store.add_comment(payload["id"], payload["comment"], payload["revision"])
                elif self.path == "/api/view":
                    views.save(payload["name"], payload["filters"])
                    result = views.show(payload["name"], refresh=True)
                elif self.path == "/api/view-refresh":
                    result = views.show(payload["name"], refresh=True)
                elif self.path == "/api/retry":
                    intake.retry(int(payload["id"]))
                    result = intake.state()
                elif self.path == "/api/reindex":
                    result = search().rebuild()
                elif self.path == "/api/profile":
                    result = update_profile(root, payload)
                else:
                    self.failure(HTTPStatus.NOT_FOUND, "지원하는 작업이 아닙니다.")
                    return
                self.respond(HTTPStatus.OK, result)
            except (ValueError, TypeError, KeyError, OSError, sqlite3.Error) as error:
                self.failure(HTTPStatus.BAD_REQUEST, str(error))

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vault", type=Path, default=Path.cwd())
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--vectors", action="store_true")
    parser.add_argument("--framework-report", type=Path, help="공개 Framework --history 출력 사본")
    args = parser.parse_args()
    if not sys.stdin.isatty():
        parser.error("운영자 암호 입력을 위한 대화형 터미널이 필요합니다.")
    password = getpass("대시보드 운영자 암호(12자 이상): ")
    if password != getpass("운영자 암호 확인: "):
        parser.error("운영자 암호가 일치하지 않습니다.")
    with make_server(args.vault, args.port, password, vectors=args.vectors,
                     framework_report=args.framework_report) as server:
        print(f"로컬 대시보드 http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
