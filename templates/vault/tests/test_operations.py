import http.client
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "system/tools"))

from wiki_dashboard import make_server, schedule_report_rows
from wiki_intake import Intake, RAW, SOURCES
from wiki_operations import Views, classify, instruction_metrics, review, view_match
from wiki_store import Store


class OperationsTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "vault"
        # Create only test inputs. Never duplicate an operator's live Vault, Git history or approval database.
        vault = self.root
        for domain in ("llm_wiki_knowledge", "llm_wiki_project"):
            for area in ("raw", "wiki", "project"):
                (vault / domain / area).mkdir(parents=True)
        (vault / "system").mkdir()
        (vault / "system/vault-structure-version.txt").write_bytes(b"1.0.0\n")
        (vault / ".gitignore").write_bytes(b".wiki-runtime/\n")
        (vault / "system/projects.json").write_bytes(b'{"projects":{"example-project":"Contributor"}}\n')
        (vault / "AGENTS.md").write_bytes(b"# Synthetic test guide\n")
        (vault / "README.md").write_bytes(b"# Synthetic test notes\n")
        self.raw = RAW[0] + "/evidence.md"
        (self.root / self.raw).write_text("# 후보 시험\n\n검토 근거 #표본 [[연계]]", encoding="utf-8")
        self.store = Store(self.root)

    def submit_candidate(self, document=1):
        return self.store.submit(self.raw, f"llm_wiki_knowledge/wiki/{document}.md", f"합성 문서 {document}",
                                 "# 승인 지식\n검색 표본", {"source_id": str(document),
                                    "source_type": "local", "category": "연구", "type": "note"})

    def test_intake_sources_cursor_concurrency_and_revocation(self):
        intake = Intake(self.root)
        for source in SOURCES:
            intake.configure(source, "fixture", True, 1)
            row = dict(id="A", path=self.raw, revision="1")
            self.assertEqual(intake.receive(source, "fixture", [row], None, "1", complete=False), 1)
            with self.assertRaises(ValueError):
                intake.receive(source, "fixture", [row], None, "2", complete=True)
            self.assertEqual(intake.receive(source, "fixture", [row | {"revision": "2"}], "1", "2", complete=True), 1)
        self.assertEqual(intake.state()["counts"]["duplicate"], 8)
        claimed = intake.claim()
        other = intake.claim()
        self.assertNotEqual(other["id"], claimed["id"])
        intake.finish(claimed, error="시험 실패")
        intake.retry(claimed["id"])
        with sqlite3.connect(intake.db_path) as db:
            db.execute("UPDATE queue SET expires=0 WHERE id=?", (other["id"],))
        intake.claim()
        self.assertNotEqual(intake.state()["counts"].get("running", 0), 2)

    def test_local_increment_and_disabled_scope_hides_knowledge(self):
        intake = Intake(self.root)
        scope = RAW[0]
        intake.configure("local", scope, True)
        self.assertEqual(intake.scan("local", scope), 1)
        self.assertEqual(intake.scan("local", scope), 0)
        self.assertEqual(intake.process()["proposed"], 1)
        proposal = self.store.candidates()[0]
        self.assertFalse(self.store.approved_documents())
        self.store.decide(proposal["id"], "approve", "합성 시험 근거", proposal["revision"])
        self.assertEqual(len(self.store.approved_documents()), 1)
        intake.configure("local", scope, False)
        self.assertFalse(self.store.approved_documents())

    def test_project_scan_routes_to_project_and_reverted_bytes_are_reprocessed(self):
        intake = Intake(self.root)
        raw = RAW[1] + "/fixture.md"
        path = self.root / raw
        path.write_text("# A", encoding="utf-8")
        intake.configure("local", RAW[1], True)
        for content in ("# A", "# B", "# A"):
            path.write_text(content, encoding="utf-8")
            self.assertEqual(intake.scan("local", RAW[1]), 1)
            self.assertEqual(intake.process()["proposed"], 1)
            rows = [c for c in self.store.candidates() if c["status"] == "pending"]
            self.assertEqual(len(rows), 1)
            candidate = rows[0]
            self.assertTrue(candidate["target"].startswith("llm_wiki_project/wiki/"))
            self.store.decide(candidate["id"], "approve", "revision confirmed", candidate["revision"])
            approved = self.store.approved_documents()
            self.assertEqual(len(approved), 1)
            self.assertEqual(approved[0]["content"], content)
        self.assertEqual(intake.scan("local", RAW[1]), 0)

    def test_identical_new_revision_reopens_review_and_uses_same_wiki_path(self):
        intake = Intake(self.root)
        intake.configure("drive", "fixture", True)
        item = dict(id="1", revision="1", path=self.raw)
        self.assertEqual(intake.receive("drive", "fixture", [item], None, "1", complete=True), 1)
        self.assertEqual(intake.process()["proposed"], 1)
        candidate = self.store.candidates()[0]
        self.store.decide(candidate["id"], "approve", "revision confirmed", candidate["revision"])
        self.assertEqual(intake.receive("drive", "fixture", [item | {"revision": "2"}], "1", "2", complete=True), 1)
        self.assertFalse(self.store.approved_documents())
        self.assertEqual(intake.process()["proposed"], 1)
        updated = [c for c in self.store.candidates() if c["status"] == "pending"][0]
        self.assertEqual(updated["target"], candidate["target"])
        self.store.decide(updated["id"], "approve", "revision confirmed", updated["revision"])
        self.assertEqual(len(self.store.approved_documents()), 1)

    def test_rc_queue_migration_preserves_queue_ids_and_approved_records(self):
        from wiki_intake import QUEUE_SCHEMA
        intake = Intake(self.root)
        intake.configure("local", RAW[0], True)
        intake.scan("local", RAW[0])
        intake.process()
        candidate = self.store.candidates()[0]
        self.store.decide(candidate["id"], "approve", "revision confirmed", candidate["revision"])
        with sqlite3.connect(intake.db_path) as db:
            db.execute("ALTER TABLE queue RENAME TO queue_new")
            db.execute(QUEUE_SCHEMA.replace("error TEXT, candidate TEXT", "error TEXT, candidate TEXT, "
                                            "UNIQUE(source, scope, item, version, hash)"))
            db.execute("INSERT INTO queue SELECT * FROM queue_new")
            original = db.execute("SELECT id, candidate FROM queue").fetchone()
            db.execute("DROP TABLE queue_new")
        migrated = Intake(self.root)
        with sqlite3.connect(migrated.db_path) as db:
            self.assertEqual(db.execute("SELECT id, candidate FROM queue").fetchone(), original)
            self.assertFalse(any(row[3] == "u" for row in db.execute("PRAGMA index_list(queue)")))
        self.assertEqual(len(self.store.approved_documents()), 1)

    def test_saved_views_invalidate_and_patterns_require_distinct_approvals(self):
        views = Views(self.root)
        views.save("연구", {})
        candidates = [self.submit_candidate(index) for index in range(3)]
        self.assertEqual(views.show("연구")["count"], 0)
        for candidate in candidates:
            self.store.decide(candidate["id"], "approve", "참고 자료", candidate["revision"])
        self.assertEqual(views.show("연구", refresh=True)["count"], 3)
        self.assertEqual(len(classify(self.store.approved_documents())), 1)
        first = self.store.candidate(candidates[0]["id"])
        self.store.decide(first["id"], "revoke", "사용 중지", first["revision"])
        result = views.show("연구")
        self.assertEqual(result["count"], 2)
        self.assertEqual(result["summary"], [])
        self.assertFalse(classify(self.store.approved_documents()))

    def test_instruction_size_is_not_a_penalty(self):
        path = self.root / "AGENTS.md"
        path.write_text("# 목차\n" + "\n".join(f"- [문서 {i}](README.md)" for i in range(220)))
        measured = instruction_metrics(path, {"lines": 200})
        self.assertEqual(measured["lines"], 221)
        self.assertEqual(measured["delta"], 21)
        self.assertEqual(measured["assessment"], "현재 구조 유지 권장")
        result = review(self.root)
        self.assertIsNone(result["score"])
        self.assertEqual(result["counts"]["instructions"], 0)

    def test_expected_inputs_and_already_resolved_context(self):
        profile = self.root / ".wiki-runtime/review-settings.json"
        scope = RAW[0]
        expected = {"expected_inputs": [["local", scope, self.raw], ["local", scope, "not-arrived"]],
                    "excluded_inputs": [["local", scope, "user-excluded"]]}
        profile.write_text(json.dumps(expected), encoding="utf-8")
        self.assertNotIn("missing", review(self.root)["counts"])
        intake = Intake(self.root)
        intake.configure("local", scope, True)
        intake.scan("local", scope)
        router = self.root / "AGENTS.md"
        text = "- 반복 운영 지침이 하위 문서와 일치하는지 실제 파일을 기준으로 검토한다.\n"
        router.write_text("# 작업 안내\n" + text + text, encoding="utf-8")
        result = review(self.root)
        self.assertEqual(result["counts"]["missing"], 1)
        self.assertEqual(len(result["proposals"]), 1)
        expected["context_decisions"] = {result["proposals"][0]["id"]: "ignored"}
        profile.write_text(json.dumps(expected), encoding="utf-8")
        self.assertEqual(review(self.root)["proposals"], [])

    def test_document_metadata_is_scoped_to_verified_revision(self):
        first = self.store.submit(self.raw, "llm_wiki_knowledge/wiki/7.md", "기존 문서", "# 승인 지식",
                                  {"aliases": None, "source_revision": "caller-claim"})
        self.store.decide(first["id"], "approve", "합성 문서", first["revision"])
        document = self.store.approved_documents()[0]
        metadata = document["document_metadata"]
        self.assertEqual(metadata["candidate_id"], first["id"])
        self.assertEqual(metadata["approval_status"], "approved")
        self.assertEqual(metadata["verification_status"], "revision-checked")
        self.assertEqual(metadata["content_hash"], document["hash"])
        self.assertEqual(len(metadata["document_id"]), 64)
        self.assertEqual(metadata["source_revision"], first["source_hash"])
        self.assertIsNone(document["metadata"]["aliases"])
        self.assertIsNone(review(self.root)["score"])

    def test_seoul_view_boundary_and_report_record_validation(self):
        early_korea = {"updated_at": "2026-12-22T16:00:00+00:00", "metadata": {"tags": None}}
        self.assertTrue(view_match(early_korea, {"since": "2026-12-23", "until": "2026-12-23"}))
        self.assertFalse(view_match(early_korea, {"until": "2026-12-22"}))
        self.assertFalse(view_match(early_korea, {"tag": "sample"}))
        path = self.root / ".wiki-runtime/schedule.json"
        row = {"project_id": "llm-wiki-framework", "schedule_type": "daily",
               "status": "completed", "execution_environment": "local", "source_commit": "1" * 40,
               "scheduled_at": "2026-12-23T03:00:00+09:00", "completed_at": None, "result_commit": "2" * 40,
               "private": "합성 제외 속성"}
        path.write_text(json.dumps({"records": [row, row | {"scheduled_at": "bad"},
                                                 row | {"result_commit": "bad"}]}))
        saved = schedule_report_rows(path)
        self.assertEqual(len(saved), 1)
        self.assertNotIn("private", saved[0])
        path.write_text("[]")
        with self.assertRaises(ValueError):
            schedule_report_rows(path)

    def test_reduced_duplicate_group_does_not_reuse_an_applied_id(self):
        path = self.root / "AGENTS.md"
        instruction = "- 중복된 운영 원칙은 상위 안내와 하위 목차에서 대조해 확인한다.\n"
        path.write_text("# 운영\n" + instruction * 3)
        original = review(self.root)["proposals"]
        self.assertEqual(len(original), 1)
        self.assertEqual(original[0]["lines"], [3, 4])
        rules = self.root / ".wiki-runtime/review-settings.json"
        rules.write_text(json.dumps({"context_decisions": {original[0]["id"]: "applied"}}))
        path.write_text("# 운영\n" + instruction * 2)
        pending = review(self.root)["proposals"]
        self.assertEqual(len(pending), 1)
        self.assertNotEqual(pending[0]["id"], original[0]["id"])
        self.assertEqual(pending[0]["lines"], [3])

    def test_http_decision_requires_session_origin_revision_and_comment(self):
        candidate = self.submit_candidate()
        server = make_server(self.root, 0, "synthetic-passphrase")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        origin = f"http://127.0.0.1:{server.server_port}"

        def call(path, payload=None, headers=None):
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port)
            try:
                method = "POST" if payload is not None else "GET"
                defaults = {"Origin": origin, "Content-Type": "application/json"}
                connection.request(method, path, json.dumps(payload) if payload is not None else None,
                                   defaults | (headers or {}))
                response = connection.getresponse()
                return response.status, response.getheaders(), json.loads(response.read())
            finally:
                connection.close()

        self.assertEqual(call("/api/candidates")[0], 401)
        self.assertEqual(call("/api/decision", {})[0], 403)
        status, headers, credentials = call("/api/login", {"password": "synthetic-passphrase"})
        self.assertEqual(status, 200)
        cookie = dict(headers)["Set-Cookie"].split(";", 1)[0]
        auth = {"Cookie": cookie, "X-Wiki-CSRF": credentials["csrf"]}
        action = {"id": candidate["id"], "revision": candidate["revision"], "decision": "approve"}
        self.assertEqual(call("/api/decision", action, auth)[0], 400)
        code, _, commented = call("/api/comment", action | {"comment": "먼저 남긴 검토 의견"}, auth)
        self.assertEqual(code, 200)
        self.assertEqual(commented["status"], "pending")
        self.assertEqual(commented["comments"][0]["body"], "먼저 남긴 검토 의견")
        self.assertFalse(self.store.approved_documents())
        action["revision"] = commented["revision"]
        self.assertEqual(call("/api/decision", action | {"comment": "합성 승인"},
                              auth | {"Origin": "https://example.invalid"})[0], 403)
        self.assertEqual(call("/api/decision", action | {"comment": "합성 승인"}, auth)[0], 200)
        self.assertEqual(len(self.store.approved_documents()), 1)
        self.assertEqual(call("/api/decision", action | {"comment": "재사용 확인"}, auth)[0], 400)


if __name__ == "__main__":
    unittest.main()
