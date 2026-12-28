from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


TOOLS = Path(__file__).resolve().parents[1] / "system/tools"
sys.path.insert(0, str(TOOLS))
ops = runpy.run_path(str(TOOLS / "wiki_store.py"))
Store = ops["Store"]
StoreError = ops["StoreError"]
ConflictError = ops["ConflictError"]
SOURCE = "llm_wiki_knowledge/raw/source.md"
TARGET = "llm_wiki_knowledge/wiki/note.md"


class StoreTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        for domain in ("llm_wiki_knowledge", "llm_wiki_project"):
            for area in ("raw", "wiki", "project"):
                (self.root / domain / area).mkdir(parents=True)
        (self.root / "system").mkdir()
        (self.root / "system/vault-structure-version.txt").write_text("1.0.0\n")
        (self.root / ".gitignore").write_text(".wiki-runtime/\n")
        self.source = self.root / SOURCE
        self.source.write_text("검토할 근거", encoding="utf-8")
        self.target = self.root / TARGET

    def submit(self, store, content="# 검토할 내용\n", metadata=None):
        return store.submit(SOURCE, TARGET, "검토 문서", content, metadata)

    def approve(self, store, row):
        return store.decide(row["id"], "approve", "근거와 변경 내용을 확인했습니다.", row["revision"])

    def test_comments_and_status_fields_do_not_approve(self):
        store = Store(self.root)
        row = self.submit(store, metadata={"status": "approved", "actor": "user", "project": "예시"})
        comment = store.add_comment(row["id"], "수정안을 확인했습니다.", row["revision"])
        self.assertEqual(comment["status"], "pending")
        self.assertEqual(len(comment["comments"]), 1)
        self.assertFalse(comment["decisions"])
        self.assertFalse(store.approved_documents())
        self.assertFalse(self.target.exists())
        with self.assertRaises(ConflictError):
            self.approve(store, row)
        with self.assertRaises(StoreError):
            store.decide(row["id"], "approve", " ", comment["revision"])
        decision = self.approve(store, comment)
        self.assertEqual(decision["status"], "approved")
        self.assertEqual(decision["decisions"][0]["actor"], "user")
        self.assertEqual(self.target.read_bytes(), decision["content"].encode())
        live = Store(self.root).approved_documents()[0]
        self.assertEqual(live["metadata"]["project"], "예시")
        self.assertEqual(live["hash"], row["proposed_hash"])
        self.assertEqual(self.submit(store, metadata=live["metadata"])["id"], row["id"])

    def test_hold_changes_reject_and_explicit_revocation(self):
        store = Store(self.root)
        row = self.submit(store)
        for action, status in (("hold", "held"), ("request_changes", "changes_requested"), ("reject", "rejected")):
            row = store.decide(row["id"], action, "추가 근거가 필요합니다.", row["revision"])
            self.assertEqual(row["status"], status)
        self.assertFalse(self.target.exists())
        self.assertFalse(store.approved_documents())
        approved = self.approve(store, self.submit(store, "수정된 내용"))
        revoked = store.decide(approved["id"], "revoke", "읽기 승인을 철회합니다.", approved["revision"])
        self.assertEqual(revoked["status"], "revoked")
        self.assertEqual(self.target.read_text(), "수정된 내용")
        self.assertEqual(store.approved_documents(), [])

    def test_read_only_does_not_create_or_mutate_runtime(self):
        self.assertEqual(Store(self.root, read_only=True).approved_documents(), [])
        self.assertFalse((self.root / ".wiki-runtime").exists())
        store = Store(self.root)
        row = self.approve(store, self.submit(store))
        observer = Store(self.root, read_only=True)
        with self.assertRaises(StoreError):
            self.submit(observer)
        self.assertEqual(len(observer.approved_documents()), 1)
        previous = self.source.read_bytes()
        self.source.unlink()
        self.assertEqual(observer.approved_documents(), [])
        self.assertEqual(observer.candidate(row["id"])["status"], "stale")
        self.source.write_bytes(previous)
        self.assertEqual(len(store.approved_documents()), 1)

    def test_live_intake_scope_and_source_revision_are_bound(self):
        intake = runpy.run_path(str(TOOLS / "wiki_intake.py"))["Intake"](self.root)
        intake.configure("drive", "승인된 폴더", True)
        item = {"id": "예시 문서", "revision": "1", "path": SOURCE}
        intake.receive("drive", "승인된 폴더", [item], None, None, complete=True)
        claimed = intake.claim()
        store = Store(self.root)
        with self.assertRaises(StoreError):
            store.submit(SOURCE, TARGET, "제목", "내용", intake_id=9999)
        with self.assertRaises(StoreError):
            other = self.source.parent / "다른 원본.md"
            other.write_bytes(self.source.read_bytes())
            store.submit(other.relative_to(self.root).as_posix(), TARGET, "제목", "내용", intake_id=claimed["id"])
        candidate = store.submit(
            SOURCE, TARGET, "제목", "내용",
            {"source_revision": "위조 버전", "source_scope": "위조 폴더"}, intake_id=claimed["id"],
        )
        intake.finish(claimed, candidate=candidate["id"])
        approved = self.approve(store, candidate)
        self.assertEqual(approved["metadata"]["source_scope"], "승인된 폴더")
        self.assertEqual(approved["source_revision"], "1")
        observer = Store(self.root, read_only=True)
        self.assertEqual(len(observer.approved_documents()), 1)
        intake.configure("drive", "승인된 폴더", False)
        self.assertEqual(observer.approved_documents(), [])
        intake.configure("drive", "승인된 폴더", True)
        intake.receive("drive", "승인된 폴더", [item | {"revision": "2"}], None, None, complete=True)
        self.assertEqual(store.approved_documents(), [])
        self.assertEqual(store.candidate(approved["id"])["status"], "stale")

    def test_approval_expires_on_source_or_destination_change(self):
        store = Store(self.root)
        row = self.submit(store)
        self.target.write_text("검토 뒤 작성한 문서", encoding="utf-8")
        with self.assertRaises(ConflictError):
            self.approve(store, row)
        self.assertEqual(self.target.read_text(), "검토 뒤 작성한 문서")
        self.assertEqual(store.candidate(row["id"])["status"], "stale")
        row = self.approve(store, self.submit(store))
        self.source.chmod(0)
        self.assertEqual(store.approved_documents(), [])
        self.source.chmod(0o600)
        self.assertEqual(store.candidate(row["id"])["status"], "stale")
        self.assertEqual(store.approved_documents(), [])

    def test_explicit_legacy_review_and_replacement(self):
        store = Store(self.root)
        self.target.write_bytes(b"# Legacy\r\n")
        self.assertEqual(store.approved_documents(), [])
        candidate = store.migrate(TARGET, "이전할 문서")
        self.assertEqual(candidate["status"], "pending")
        self.assertEqual(store.approved_documents(), [])
        legacy = self.approve(store, candidate)
        self.assertEqual(self.target.read_bytes(), b"# Legacy\r\n")
        replacement = self.submit(store, "새로 검토할 내용")
        self.assertEqual(replacement["before_content"], "# Legacy\r\n")
        replacement = self.approve(store, replacement)
        self.assertEqual(store.candidate(legacy["id"])["status"], "superseded")
        self.assertEqual([row["id"] for row in store.approved_documents()], [replacement["id"]])

    def test_invalid_paths_and_symlink_are_excluded(self):
        store = Store(self.root)
        for target in ("/etc/note.md", "system/note.md", "llm_wiki_knowledge/wiki/../raw/note.md",
                       "llm_wiki_knowledge/wiki/AGENTS.md", "llm_wiki_knowledge/wiki/.git/note.md"):
            with self.subTest(target=target), self.assertRaises(StoreError):
                store.submit(SOURCE, target, "제목", "새 내용")
        alias = self.root / "llm_wiki_knowledge/wiki/linked"
        alias.symlink_to(self.source.parent, target_is_directory=True)
        with self.assertRaises(StoreError):
            store.submit(SOURCE, f"{alias.relative_to(self.root)}/source.md", "제목", "새 내용")
        row = self.submit(store)
        self.target.symlink_to(self.source)
        with self.assertRaises(ConflictError):
            self.approve(store, row)
        self.assertEqual(self.source.read_text(), "검토할 근거")

    def test_store_does_not_follow_a_runtime_symlink(self):
        external = TemporaryDirectory()
        self.addCleanup(external.cleanup)
        (self.root / ".wiki-runtime").symlink_to(external.name, target_is_directory=True)
        with self.assertRaises(StoreError):
            Store(self.root)
        self.assertEqual(list(Path(external.name).iterdir()), [])

    def test_new_file_race_keeps_the_competing_file(self):
        store = Store(self.root)
        row = self.submit(store)
        link = os.link

        def create_before_link(*args, **kwargs):
            self.target.write_text("동시에 만든 문서", encoding="utf-8")
            return link(*args, **kwargs)

        with patch.object(os, "link", side_effect=create_before_link), self.assertRaises(ConflictError):
            self.approve(store, row)
        self.assertEqual(self.target.read_text(), "동시에 만든 문서")
        self.assertEqual(store.approved_documents(), [])

    def test_concurrent_approvals_publish_one_snapshot(self):
        store = Store(self.root)
        proposals = [self.submit(store, f"후보 {i}") for i in range(2)]

        def attempt(row):
            try:
                return self.approve(Store(self.root), row)["id"]
            except ConflictError:
                return None

        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes = list(executor.map(attempt, proposals))
        winner = next(value for value in outcomes if value)
        self.assertEqual(outcomes.count(None), 1)
        self.assertEqual([row["id"] for row in store.approved_documents()], [winner])

    def test_recovery_before_and_after_filesystem_publication(self):
        store = Store(self.root)
        row = self.submit(store)
        with patch.object(store, "_publish", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.approve(store, row)
        reopened = Store(self.root)
        interrupted = reopened.candidate(row["id"])
        self.assertEqual(interrupted["status"], "applying")
        self.assertFalse(reopened.approved_documents())
        self.assertFalse(self.target.exists())
        publish = reopened._publish

        def publish_then_interrupt(candidate):
            publish(candidate)
            raise KeyboardInterrupt

        with patch.object(reopened, "_publish", side_effect=publish_then_interrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.approve(reopened, interrupted)
        self.assertTrue(self.target.exists())
        self.assertEqual(Store(self.root).candidate(row["id"])["status"], "approved")
        self.assertEqual(len(Store(self.root, read_only=True).approved_documents()), 1)
