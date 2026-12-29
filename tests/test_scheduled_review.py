import json
import io
from contextlib import redirect_stdout
from unittest.mock import patch
import hashlib
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / ".ops/scripts"
sys.path.insert(0, str(SCRIPTS))

from qa_journal import CHECKS, REF, GitJournal, JournalError, LocalJournal, git, git_text
from qa_review import instruction_metrics, missing_tree_entries
import qa_review
from scheduled_review import LEASE, SEOUL, archive, assert_source, due, execute, new_record, reconcile, scope_key, slot_key


MONDAY = datetime(2026, 12, 28, 9, tzinfo=SEOUL)
COMMIT = "a" * 40
TREE = "b" * 40


def successful(root, commit, checkpoints, heartbeat):
    for name in sorted(CHECKS):
        heartbeat(name, "passed", {"framework": {"lines": 42}} if name == "instructions" else None)


class ScheduledReviewTests(unittest.TestCase):
    def test_reference_integrity_controls_exit_status_and_keeps_evidence(self):
        from uuid import uuid4
        from tempfile import gettempdir
        import shutil
        root = Path(gettempdir()) / ("wiki-check-" + uuid4().hex)
        root.mkdir()
        self.addCleanup(shutil.rmtree, root)
        folder = root / ".ops/aapf"
        folder.mkdir(parents=True)
        expected = b"approved fixture"
        for name in (*qa_review.REQUIRED_DOCS, *qa_review.ROUTERS):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"# Fixture\n")
        note = folder / "reference.md"
        (folder / "manifest.json").write_text(json.dumps({
            "initialization_status": "INITIALIZING",
            "files": {"reference.md": {"sha256": hashlib.sha256(expected).hexdigest()}},
        }), encoding="utf8")
        with patch.object(qa_review, "ROOT", root), patch.object(qa_review, "git", return_value=""):
            for period in ("daily", "weekly", "monthly"):
                for data, code in ((expected, 0), (b"changed", 1), (expected, 0)):
                    note.write_bytes(data)
                    stream = io.StringIO()
                    with patch.object(sys, "argv", ["qa_review.py", period]), redirect_stdout(stream):
                        self.assertEqual(qa_review.main(), code)
                    evidence = json.loads(stream.getvalue())
                    self.assertEqual(evidence["references_ok"], code == 0)
                    self.assertEqual(evidence["reference_mismatches"], ["reference.md"] if code else [])
            for name in ("AGENTS.md", "PLAN.md"):
                path = root / name
                path.unlink()
                stream = io.StringIO()
                with patch.object(sys, "argv", ["qa_review.py", "weekly"]), redirect_stdout(stream):
                    self.assertEqual(qa_review.main(), 1)
                self.assertEqual(json.loads(stream.getvalue())["missing_documents"], [name])
                path.write_bytes(b"# Fixture\n")

    def test_schedule_in_seoul(self):
        self.assertEqual(due("weekly", MONDAY.astimezone(timezone.utc)), MONDAY)
        self.assertEqual(due("weekly", MONDAY - timedelta(seconds=1)), MONDAY - timedelta(days=7))
        local = datetime(2027, 1, 1, 9, 19, tzinfo=SEOUL)
        self.assertEqual(due("monthly", local), datetime(2026, 12, 1, 9, 20, tzinfo=SEOUL))
        self.assertEqual(due("daily", local).hour, 3)

    def test_workflow_monthly_cron_waits_for_grace(self):
        workflow = (SCRIPTS.parents[1] / ".github/workflows/framework-review.yml").read_text()
        self.assertIn("cron: '20 1 1 * *'", workflow)
        self.assertIn("'20 1 1 * *') period=monthly", workflow)
        instant = datetime(2027, 1, 1, 1, 20, tzinfo=timezone.utc)
        self.assertEqual(instant.astimezone(SEOUL).hour, 10)
        self.assertEqual(instant - due("monthly", instant), timedelta(hours=1))

    def test_live_lease_completed_reuse_and_next_period(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            journal = LocalJournal(root / ".wiki-runtime")
            self.assertEqual(journal.records(), [])
            self.assertFalse((root / ".wiki-runtime").exists())
            def while_running(*args):
                busy = execute(journal, root, "weekly", MONDAY, COMMIT, TREE, "github-actions", clock=lambda: MONDAY,
                               checks=self.no_checks)
                self.assertEqual(busy["disposition"], "running")
                overlap = execute(journal, root, "daily", due("daily", MONDAY), COMMIT, TREE, "github-actions",
                                  clock=lambda: MONDAY, checks=self.no_checks)
                self.assertEqual(overlap["disposition"], "waiting_same_day")
                successful(*args)
            result = execute(journal, root, "weekly", MONDAY, COMMIT, TREE, "local", clock=lambda: MONDAY,
                             checks=while_running)
            self.assertEqual(result["status"], "completed")
            repeated = execute(journal, root, "weekly", MONDAY, COMMIT, TREE, "github-actions", clock=lambda: MONDAY,
                               checks=self.no_checks)
            self.assertEqual(repeated["disposition"], "reused")
            self.assertEqual(repeated["run_id"], result["run_id"])
            daily = execute(journal, root, "daily", due("daily", MONDAY), COMMIT, TREE, "github-actions",
                            clock=lambda: MONDAY, checks=self.no_checks)
            self.assertEqual(daily["disposition"], "cross_period_reuse")
            self.assertIn("semantic_review", daily["unchecked_scope"])

    def no_checks(self, *args):
        self.fail("완료했거나 실행 중인 작업은 다시 검사하지 않습니다.")

    def test_expired_lease_restores_checkpoint_and_failed_attempt_retries(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            journal = LocalJournal(root / ".wiki-runtime")
            record = new_record("weekly", MONDAY, COMMIT, TREE, MONDAY, "local")
            record["checks"]["references"] = "passed"
            journal.update(slot_key("weekly", MONDAY, COMMIT, TREE), lambda _: record)
            instant = MONDAY + LEASE + timedelta(seconds=1)
            def failing(root, commit, checkpoints, heartbeat):
                self.assertEqual(checkpoints["references"], "passed")
                heartbeat("framework_tests", "failed")
            failed = execute(journal, root, "weekly", MONDAY, COMMIT, TREE, "github-actions", clock=lambda: instant,
                             checks=failing)
            self.assertEqual((failed["status"], failed["attempt"]), ("failed", 2))
            self.assertNotEqual(failed["run_id"], record["run_id"])
            recovered = execute(journal, root, "weekly", MONDAY, COMMIT, TREE, "local", clock=lambda: instant,
                                checks=successful)
            self.assertEqual((recovered["status"], recovered["attempt"]), ("completed", 3))

    def test_git_journal_remote_coordination_and_public_record(self):
        with TemporaryDirectory() as directory:
            base = Path(directory)
            remote = base / "remote.git"
            local = base / "local"
            peer = base / "peer"
            git(base, "init", "--bare", str(remote))
            git(base, "clone", str(remote), str(local))
            git(base, "clone", str(remote), str(peer))
            with self.assertRaises(JournalError):
                GitJournal(local)
            journal = GitJournal(local, verify_origin=False)
            other = GitJournal(peer, verify_origin=False)
            def while_running(*args):
                blocked = execute(other, peer, "weekly", MONDAY, COMMIT, TREE, "github-actions", clock=lambda: MONDAY,
                                  checks=self.no_checks)
                self.assertEqual(blocked["disposition"], "running")
                successful(*args)
            local_result = execute(journal, local, "weekly", MONDAY, COMMIT, TREE, "local", clock=lambda: MONDAY,
                                   checks=while_running)
            cloud = execute(other, peer, "weekly", MONDAY, COMMIT, TREE, "github-actions", clock=lambda: MONDAY,
                            checks=self.no_checks)
            self.assertEqual(cloud["disposition"], "reused")
            self.assertEqual(cloud["result_commit"], local_result["result_commit"])
            key = slot_key("weekly", MONDAY, COMMIT, TREE)
            lines = git_text(remote, "ls-tree", "-r", "--name-only", REF).splitlines()
            self.assertEqual(sorted(lines), sorted([key, scope_key(MONDAY, COMMIT, TREE)]))
            result = json.loads(git_text(remote, "show", f"{REF}:{key}"))
            self.assertEqual(result["source_tree"], TREE)
            self.assertNotIn(directory, json.dumps(result))
            self.assertEqual(other.records(include_commits=True)[0]["result_commit"], cloud["result_commit"])

    def test_push_failure_never_reports_remote_result(self):
        with TemporaryDirectory() as directory:
            base = Path(directory)
            local = base / "local"
            remote = base / "remote.git"
            git(base, "init", "--bare", str(remote))
            git(base, "clone", str(remote), str(local))
            git(remote, "config", "receive.hideRefs", REF)
            journal = GitJournal(local, verify_origin=False)
            with self.assertRaises(JournalError):
                execute(journal, local, "weekly", MONDAY, COMMIT, TREE, "local", clock=lambda: MONDAY,
                        checks=self.no_checks)
            self.assertIsNone(journal.head())
            git(remote, "config", "--unset", "receive.hideRefs")
            result = execute(journal, local, "weekly", MONDAY, COMMIT, TREE, "local", clock=lambda: MONDAY,
                             checks=successful)
            self.assertEqual(result["status"], "completed")

    def test_reads_cloud_observation_without_promoting_it_to_authoritative_run(self):
        with TemporaryDirectory() as directory:
            base = Path(directory)
            remote = base / "remote.git"
            local = base / "local"
            git(base, "init", "--bare", str(remote))
            git(base, "clone", str(remote), str(local))
            journal = GitJournal(local, verify_origin=False)
            key = f"cloud-observations/{MONDAY.date()}/weekly/{COMMIT}.json"
            record = dict(source_commit=COMMIT, source_tree=TREE, schedule_type="weekly",
                          execution_environment="chatgpt-cloud", status="completed",
                          scheduled_at=MONDAY.isoformat(), completed_at=MONDAY.isoformat(),
                          checked_scope=dict.fromkeys(CHECKS, "passed"), unchecked_scope=["private_vault"],
                          excluded="/private/fixture")
            oid = journal.commit(None, key, record)
            git(local, "push", "origin", f"{oid}:{REF}")
            self.assertEqual(journal.records(), [])
            rows = journal.cloud_observations()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["result_commit"], oid)
            self.assertNotIn("excluded", rows[0])

    def test_snapshot_and_reconcile_preserve_dirty_and_moved_files(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            git(root, "init", "-b", "main")
            tracked = root / "README.md"
            tracked.write_text("fixed", encoding="utf-8")
            git(root, "add", "README.md")
            git(root, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.org",
                "-c", "commit.gpgSign=false", "commit", "-m", "baseline")
            commit, tree = assert_source(root, "HEAD")
            git(root, "update-ref", "refs/remotes/origin/main", commit)
            tracked.replace(root / "Moved.md")
            (root / "Moved.md").write_text("dirty", encoding="utf-8")
            state = reconcile(root)
            self.assertEqual(state["relationship"], "identical_revision")
            self.assertTrue(state["dirty"])
            self.assertEqual(state["local_tree"], tree)
            with TemporaryDirectory() as destination:
                target = Path(destination)
                archive(root, commit, target)
                self.assertEqual((target / "README.md").read_text(encoding="utf-8"), "fixed")
                self.assertFalse((target / "Moved.md").exists())

    def test_long_navigation_is_not_a_penalty(self):
        with TemporaryDirectory() as directory:
            router = Path(directory) / "AGENTS.md"
            router.write_text("# 목차\n\n```text\n" + "\n".join(f"├── 경로-{i}" for i in range(220)) + "\n```\n", encoding="utf-8")
            result = instruction_metrics(router)
            self.assertEqual(result["lines"], 224)
            self.assertEqual(result["tree"], 220)
            self.assertEqual(result["recommendation"], "현재 구조 유지 권장")

    def test_router_explicit_paths_and_partial_tree(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "docs").mkdir()
            (root / "docs/index.md").touch()
            (root / "not-listed.md").touch()
            router = root / "AGENTS.md"
            router.write_text("```text\n├── docs/  · 문서\n│   ├── index.md  · 목차\n│   └── missing.md\n"
                              "└── AGENTS.md\n```\n", encoding="utf-8")
            self.assertEqual(missing_tree_entries(router), ["docs/missing.md"])


if __name__ == "__main__":
    unittest.main()
