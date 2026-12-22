import hashlib
import json
import uuid, shutil
import unittest
from pathlib import Path
from review import check


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = Path.cwd() / ("test-" + uuid.uuid4().hex)
        tmp.mkdir()
        self.addCleanup(shutil.rmtree, tmp)
        self.root = tmp
        for domain in ("knowledge", "project"):
            (self.root / ("llm_wiki_" + domain) / "wiki").mkdir(parents=True)
        self.note = self.root / "llm_wiki_knowledge/wiki/example.md"
        self.source = self.root / "source.txt"
        self.source.write_bytes(b"example")
        self.claim = dict(text="test", source="source.txt", location="1", scope="example",
                          type="fact", confidence="low", review="verified", by="agent",
                          date="2026-12-23", sha256=hashlib.sha256(b"example").hexdigest())

    def write_record(self, **opts):
        data = dict(id="a", author="ai", index=["study", "research"], topic=["example"],
                    category=["demo"], claims=[self.claim])
        data.update(opts)
        self.note.write_text("<!-- wiki-review-v1\n"+json.dumps(data)+"\n-->", encoding="utf-8")

    def test_separate_axes(self):
        self.write_record()
        report = check(self.root)
        self.assertEqual(report["distinct"]["index"], ["research","study"])
        self.assertEqual(report["distinct"]["category"], ["demo"])
        self.assertEqual(report["counts"]["documented_checks"], 1)
        self.assertNotIn("read",report["counts"])

    def test_change_and_conflict(self):
        self.claim["disputed"] = True
        self.write_record()
        self.source.write_bytes(b"change")
        row = check(self.root)["review"][0]
        self.assertEqual(row["priority"],1)
        self.assertEqual(row["reasons"],["disputed","source fingerprint"])

    def test_unregistered(self):
        self.note.write_text("legacy",encoding="utf-8")
        self.assertEqual(check(self.root)["counts"]["unregistered"],1)

    def test_missing_links(self):
        self.write_record(read=True, links=["absent"])
        reasons = check(self.root)["review"][0]["reasons"]
        self.assertIn("broken link absent",reasons)
        self.assertIn("missing human evidence",reasons)

    def test_external_path(self):
        self.claim["source"]="../outside"
        self.write_record()
        self.assertIn("source unavailable",check(self.root)["review"][0]["reasons"])


if __name__ == "__main__":
    unittest.main()
