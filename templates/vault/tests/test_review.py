import unittest
import runpy
from pathlib import Path

ops = runpy.run_path(str(Path(__file__).resolve().parents[1] / "system/tools/wiki_review.py"))
approved = dict(revision="1", approved_revision="1", readable=True, status="approved",
                comment="purpose", actor="user", project="p", category="c", source="local",
                type="note", updated="2026-01-01", summary="text")


class ReviewTests(unittest.TestCase):
    def test_scope(self):
        rejected = [{"status":"pending"}, {"readable":False}, {"comment":" "}, {"revision":"2"}]
        docs = [dict(approved, id=str(i)) | x for i,x in enumerate(rejected + [{}])]
        result = ops["views"](dict(documents=docs, views=[dict(name="p", filters={"project":"p"})]))
        self.assertEqual(result[0]["versions"], {"4":"1"})

    def test_refresh(self):
        for n in (5, 6):
            docs = [dict(approved, id=str(i)) for i in range(n)]
            view = dict(name="v", filters={}, summary="old")
            self.assertEqual(ops["views"](dict(documents=docs, views=[view]))[0]["refresh"], n > 5)

    def test_intake(self):
        for src in ops["SOURCES"]:
            row = dict(source=src, id="x", revision="v")
            self.assertEqual(len(ops["intake"](dict(enabled=[src], items=[row,row]))),1)
            self.assertFalse(ops["intake"](dict(enabled=[], items=[row])))

    def test_patterns(self):
        rows = [dict(approved, id=str(i)) for i in range(3)]
        self.assertEqual(len(ops["patterns"](dict(decisions=rows))),1)
        self.assertFalse(ops["patterns"](dict(decisions=rows[:2]*2)))
        self.assertFalse(ops["patterns"](dict(decisions=rows+[dict(approved,id="4",category="other")])))

    def test_score(self):
        self.assertIsNone(ops["score"]({"counts":{}})["score"])
        counts = dict.fromkeys(ops["CHECKS"],0)
        counts.update(links=8, missing=2, views=1)
        self.assertEqual(ops["score"](dict(counts=counts))["score"],64)
