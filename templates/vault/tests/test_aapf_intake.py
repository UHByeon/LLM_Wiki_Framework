"""Synthetic AAPF receipt, routing and approval regression tests."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4


TOOLS = Path(__file__).resolve().parents[1] / "system/tools"
sys.path.insert(0, str(TOOLS))
from wiki_intake import Intake
from wiki_managed_raw import metadata
from wiki_store import Store, ConflictError


SCOPE = "llm_wiki_project/raw/inbox/fixture"
SOURCE = {"locator": "calendar.py", "revision": "r1"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


class AapfTests(unittest.TestCase):
    def setUp(self):
        if os.name == "nt":
            self.root = Path(tempfile.gettempdir()).resolve() / ("wiki-fixture-" + uuid4().hex)
            self.root.mkdir()
            self.addCleanup(shutil.rmtree, self.root)
            (self.root / ".wiki-runtime").mkdir()
        else:
            temp = tempfile.TemporaryDirectory()
            self.addCleanup(temp.cleanup)
            self.root = Path(temp.name).resolve()
        (self.root / "system").mkdir()
        (self.root / "system/vault-structure-version.txt").write_bytes(b"1.0.0\n")
        self.registry = self.root / "system/projects.json"
        self.registry.write_bytes(b'{"projects":{"fixture":"Contributor"}}')
        (self.root / ".gitignore").write_bytes(b".wiki-runtime/\n")
        for domain in ("llm_wiki_knowledge", "llm_wiki_project"):
            for area in ("raw", "wiki", "project"):
                (self.root / domain / area).mkdir(parents=True)
        self.intake = Intake(self.root)
        self.intake.configure("local", SCOPE, True)

    def stage(self, kind="project"):
        label = "decision" if kind == "project" else "lesson"
        body = "윤일을 확인한다.\r\n연속 날짜도 비교한다."
        data = (f"# {kind} / {label}\n\n- locator calendar.py\n- revision r1\n"
                f"- evidence checked\n- value reusable\n\n{body}\n").encode()
        key = [kind, SOURCE["locator"], body.replace("\r\n", "\n"), "checked", "reusable"]
        batch = kind + "-" + sha(json.dumps(key).encode())[:32]
        folder = self.root / SCOPE / batch
        folder.mkdir(parents=True)
        path = folder / (kind + ".md")
        path.write_bytes(data)
        mf = {"schema_version": 1, "project": "fixture", "batch_id": batch, "source": SOURCE,
              "request_id": None, "supersedes": None, "files": {path.name: sha(data)}}
        (folder / "manifest.json").write_bytes(json.dumps(mf).encode())
        return path

    def scan(self):
        return self.intake.scan("local", SCOPE)

    def test_targets_and_repeat_scan(self):
        project = self.stage()
        lesson = self.stage("knowledge")
        self.assertEqual(self.scan(), 2)
        self.assertEqual(self.scan(), 0)
        with patch("wiki_store.Store") as store:
            store.return_value.approved_documents.return_value = []
            store.return_value.submit.return_value = {"id":"synthetic"}
            self.assertEqual(self.intake.process(), {"proposed": 2, "failed": 0})
        expected = {
            project: f"llm_wiki_project/project/fixture/records/{project.parent.name}.md",
            lesson: f"llm_wiki_project/wiki/shared/fixture-{lesson.parent.name}.md",
        }
        calls = store.return_value.submit.call_args_list
        self.assertEqual(len(calls), 2)
        for call in calls:
            src, target, _, _, meta = call.args
            self.assertEqual(expected.pop(self.root / src), target)
            self.assertEqual(meta["source_location"], "calendar.py")
            self.assertEqual(meta["aapf_revision"], "r1")
            self.assertEqual(meta["project"], "fixture")
            self.assertFalse((self.root / target).exists())
        self.assertEqual(expected, {})

    def test_incomplete_then_complete(self):
        mf = self.stage().parent / "manifest.json"
        original = mf.read_bytes()
        mf.unlink()
        self.assertEqual(self.scan(), 0)
        mf.write_bytes(original)
        self.assertEqual(self.scan(), 1)

    def test_hash_role_type_and_invalid_manifest(self):
        path = self.stage()
        mf = path.parent / "manifest.json"
        original = json.loads(mf.read_bytes())
        for new in ({"batch_id":"other"}, {"schema_version":True}, {"project":"other"},
                    {"files":{path.name:"0"*64}}, {"source":SOURCE | {"revision":"r2"}}):
            with self.subTest(new=new), self.assertRaises(ValueError):
                mf.write_bytes(json.dumps(original | new).encode())
                self.scan()
        mf.write_bytes(b'{"project":"other",' + json.dumps(original).encode()[1:])
        with self.assertRaises(ValueError):
            self.scan()
        data = path.read_bytes()
        for changed in [data.replace(b"decision", b"lesson"), data + b"changed"]:
            path.write_bytes(changed)
            mf.write_bytes(json.dumps(original | {"files": {path.name:sha(changed)}}).encode())
            with self.assertRaises(ValueError):
                self.scan()
        path.write_bytes(data)
        mf.write_bytes(json.dumps(original).encode())
        self.registry.write_bytes(b'{"projects":{"fixture":"Reader"}}')
        with self.assertRaises(ValueError):
            self.scan()
        self.assertEqual(self.intake.state()["counts"], {})

    def test_wrong_path_or_extra_file(self):
        path = self.stage()
        other = path.with_name("knowledge.md")
        other.write_bytes(path.read_bytes())
        with self.assertRaises(ValueError):
            self.scan()
        with self.assertRaises(ValueError):
            metadata(self.root, other.relative_to(self.root).as_posix())
        with self.assertRaises(ValueError):
            metadata(self.root, SCOPE + "/" + path.parent.name + "/nested/" + path.name)

    def test_changed_manifest_needs_new_receipt_even_if_payload_unchanged(self):
        mf = self.stage().parent / "manifest.json"
        self.assertEqual(self.scan(), 1)
        old = self.intake.claim()
        mf.write_bytes(mf.read_bytes() + b"\n")
        with self.assertRaises(ValueError):
            self.intake.propose(old)
        self.assertEqual(self.scan(), 1)
        self.assertEqual(self.scan(), 0)
        with closing(self.intake.connect()) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM queue").fetchone()[0], 2)

    def test_legacy_inbox_keeps_default_target(self):
        path = self.root / SCOPE / "sample-01/knowledge.md"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"# knowledge / lesson\n")
        self.assertEqual(self.scan(), 1)
        with patch("wiki_store.Store") as store:
            store.return_value.approved_documents.return_value = []
            self.intake.propose(self.intake.claim())
        args = store.return_value.submit.call_args.args
        self.assertRegex(args[1], r"^llm_wiki_project/wiki/[a-f0-9]{16}\.md$")
        self.assertNotIn("aapf_kind", args[4])

    @unittest.skipUnless(os.name == "posix", "POSIX approval store required")
    def test_changed_manifest_expires_candidates_and_approved_documents(self):
        project = self.stage()
        lesson = self.stage("knowledge")
        self.assertEqual(self.scan(), 2)
        self.assertEqual(self.intake.process(), {"proposed": 2, "failed": 0})
        store = Store(self.root)
        candidates = {self.root / r["source"]:r for r in store.candidates()}
        self.assertEqual(store.approved_documents(), [])
        row = candidates[project]
        mf = project.parent / "manifest.json"
        mf.write_bytes(mf.read_bytes() + b" ")
        with self.assertRaises(ConflictError):
            store.decide(row["id"], "approve", "synthetic reason", row["revision"])
        self.assertFalse((self.root / row["target"]).exists())
        row = candidates[lesson]
        store.decide(row["id"], "approve", "synthetic reason", row["revision"])
        self.assertEqual(len(store.approved_documents()), 1)
        self.registry.write_bytes(b'{"projects":{"fixture":"Reader"}}')
        self.assertEqual(store.approved_documents(), [])
        self.assertEqual(store.candidate(row["id"])["status"], "stale")
