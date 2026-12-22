import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


TOOLS = Path(__file__).resolve().parents[1] / "system/tools"
sys.path.insert(0, str(TOOLS))
from wiki_benchmark import benchmark, prepare
from wiki_search import Search, keyword_rank
from wiki_store import Store


class FixtureModel:
    def __init__(self):
        self.calls = []

    def encode(self, texts, *, normalize_embeddings):
        self.calls.extend(texts)
        assert normalize_embeddings
        vectors = []
        for text in texts:
            index = 1 if "장애 복구" in text or "되살리기" in text else 0
            vectors.append([float(position == index) for position in range(1024)])
        return vectors


class SearchTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.items = prepare(self.root)
        self.search = Search(self.root)

    def item_ids(self, result):
        return {row["id"] for row in result["results"]}

    def test_exact_reference_and_korean_with_metadata_filter(self):
        exact = self.search.query("푸른배포차량", "exact")["results"][0]
        self.assertEqual(exact["heading"], "제한 조건")
        self.assertEqual(exact["citation"]["path"], "llm_wiki_knowledge/wiki/deploy.md")
        self.assertEqual(exact["citation"]["line_start"], 5)
        self.assertEqual(exact["citation"]["hash"], self.items["deploy"]["proposed_hash"])
        self.assertEqual(self.item_ids(self.search.query("FRM-4231", "keyword", {"project": "FIXTURE"})),
                         {self.items["deploy"]["id"]})
        korean = self.search.query("푸른배포차량의", "keyword", {"tag": "release"})
        self.assertEqual(self.item_ids(korean), {self.items["deploy"]["id"]})
        self.assertFalse(self.search.query("FRM-4231", "keyword", {"domain": "garden"})["results"])

    def test_pending_documents_and_forged_metadata_are_excluded(self):
        self.assertFalse(self.search.query("AB-QZX-999", "exact")["results"])
        self.assertFalse(self.search.query("미승인합성문자열", "keyword")["results"])
        self.assertNotIn(self.items["pending"]["id"], {node["id"] for node in self.search.relationships()["nodes"]})
        with self.assertRaises(ValueError):
            self.search.query("AB-QZX-999", "keyword", {"status": "approved", "readable": True})

    def test_search_rechecks_source_after_ranking(self):
        def change_source(*args):
            (self.root / self.items["deploy"]["source"]).write_text("수정된 합성 원본", encoding="utf-8")
            return keyword_rank(*args)

        with patch("wiki_search.keyword_rank", side_effect=change_source):
            result = self.search.query("FRM-4231", "keyword")
        self.assertNotIn(self.items["deploy"]["id"], self.item_ids(result))
        self.assertTrue(result["limitations"])

    def test_revoke_excludes_nodes_edges_and_cached_vectors(self):
        model = FixtureModel()
        store = Store(self.root)
        deploy = self.items["deploy"]["id"]
        restore = self.items["restore"]["id"]
        graph = self.search.relationships({"domain": "ops"})
        self.assertIn({"source": deploy, "target": restore, "kind": "link", "label": ""}, graph["edges"])
        self.assertTrue(any(edge["kind"] == "entity" for edge in graph["edges"]))
        with patch("wiki_search.load_embedding_model", return_value=(model, Path("fixture-1"))):
            self.assertGreater(self.search.rebuild()["embedded"], 0)
            current = store.candidate(restore)
            store.decide(restore, "revoke", "합성 시험 문서의 승인을 철회합니다.", current["revision"])
            result = self.search.query("서비스 되살리기", "vector")
        graph = self.search.relationships()
        self.assertNotIn(restore, self.item_ids(result))
        self.assertNotIn(restore, {node["id"] for node in graph["nodes"]})
        self.assertFalse(any(restore in (edge["source"], edge["target"]) for edge in graph["edges"]))

    def test_vector_hybrid_and_incremental_cache(self):
        model = FixtureModel()
        with (patch("wiki_search.load_embedding_model", return_value=(model, Path("fixture-1"))),
              patch("wiki_search.load_sqlite_vec", side_effect=ImportError)):
            first = self.search.rebuild()
            self.assertEqual(first["documents"], 4)
            self.assertEqual(first["chunks"], first["embedded"])
            calls = len(model.calls)
            self.assertEqual(first, self.search.rebuild())
            self.assertEqual(calls, len(model.calls))
            vector = self.search.query("서비스 되살리기", "vector")
            self.assertEqual(vector["mode"], "vector")
            self.assertEqual(vector["vector_backend"], "python-cosine")
            self.assertEqual(vector["results"][0]["id"], self.items["restore"]["id"])
            hybrid = self.search.query("FRM-4231 배포", "hybrid")
            self.assertEqual(hybrid["mode"], "hybrid")
            self.assertEqual(hybrid["results"][0]["id"], self.items["deploy"]["id"])

    def test_unavailable_models_report_keyword_fallback(self):
        with patch("wiki_search.load_embedding_model", side_effect=ImportError):
            for mode in ("vector", "hybrid"):
                with self.subTest(mode=mode):
                    result = self.search.query("FRM-4231", mode)
                    self.assertEqual(result["mode"], "keyword")
                    self.assertTrue(result["limitations"])
                    self.assertEqual(result["results"][0]["id"], self.items["deploy"]["id"])

    def test_keyword_only_dashboard_never_loads_vector_model(self):
        with patch("wiki_search.load_embedding_model") as load:
            search = Search(self.root, vectors=False)
            self.assertEqual(search.query("FRM-4231")["mode"], "keyword")
            self.assertEqual(search.rebuild()["embedded"], 0)
        load.assert_not_called()

    def test_benchmark_has_effective_mode_quality_and_latency(self):
        report = benchmark(("keyword",), 3, 1)
        keyword = report["modes"]["keyword"]
        self.assertEqual(keyword["effective_modes"], {"keyword": report["cases"]})
        self.assertGreater(keyword["ndcg"], 0)
        self.assertGreater(keyword["first_query_ms"], 0)
        self.assertGreater(keyword["p95_ms"], 0)

    @unittest.skipUnless(os.environ.get("LLM_WIKI_TEST_REAL_MODELS") == "1", "로컬 모델 실측은 명시적으로 실행")
    def test_real_bge_m3_and_sqlite_vec(self):
        result = self.search.query("시스템을 정상 상태로 되돌리는 방법", "hybrid", limit=3)
        self.assertEqual(result["mode"], "hybrid")
        self.assertEqual(result["vector_backend"], "sqlite-vec")
        self.assertIn(self.items["restore"]["id"], self.item_ids(result))


if __name__ == "__main__":
    unittest.main()
