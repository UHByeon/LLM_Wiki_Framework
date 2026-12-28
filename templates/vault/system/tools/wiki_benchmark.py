"""임시 Vault의 합성 승인 문서로 검색 품질과 실행 시간을 측정한다."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

from wiki_search import MODES, Search
from wiki_store import Store


DOCUMENTS = {
    "deploy": (
        "FRM-4231 배포 점검",
        "# 배포 전 점검\n\n롤백 지점을 저장하고 {{절차}}를 확인한다. [복원](restore.md)\n"
        "\n## 제한 조건\n\n푸른배포차량 식별자를 남긴다.\n",
        {"project": "fixture", "domain": "ops", "type": "guide", "tags": ["release"],
         "entities": ["복구"]},
    ),
    "restore": (
        "장애 복구",
        "# 복원 단계\n\n서비스가 중단되면 백업을 검증하고 정상 상태로 복원한다.\n"
        "\n## 점검\n\n확인된 스냅샷으로 되돌린 다음 상태를 검사한다.\n",
        {"project": "fixture", "domain": "ops", "type": "guide", "tags": ["restore"],
         "entities": ["복구"]},
    ),
    "quota": (
        "계정 한도",
        "# 작업량\n\nFive-hour rate limits determine the remaining API capacity.\n",
        {"project": "other", "domain": "ops", "type": "reference", "tags": ["quota"]},
    ),
    "plants": (
        "온실 식물",
        "# 주간 관리\n\n양치식물에는 일주일에 두 번 물을 준다. 기온과 흙의 상태를 기록한다.\n",
        {"project": "other", "domain": "garden", "type": "note", "tags": ["plant"]},
    ),
    "pending": (
        "비공개 대기 자료",
        "# 외부 제공 금지\n\n미승인합성문자열 AB-QZX-999.\n",
        {"project": "fixture", "domain": "ops", "type": "guide", "entities": ["복구"]},
    ),
}
CASES = (
    ("FRM-4231", ("deploy",), None),
    ("푸른배포차량의", ("deploy",), None),
    ("중단 백업", ("restore",), {"tag": "restore"}),
    ("중단된 시스템을 원래대로 되돌리는 방법", ("restore",), None),
    ("weekly fern watering", ("plants",), None),
    ("rate limits", ("quota",), None),
)


def prepare(root):
    (root / ".gitignore").write_text(".wiki-runtime/\n", encoding="utf-8")
    (root / "system").mkdir(parents=True)
    (root / "system/vault-structure-version.txt").write_text("1.0.0\n", encoding="utf-8")
    for domain in ("llm_wiki_knowledge", "llm_wiki_project"):
        for area in ("wiki", "raw", "project"):
            (root / domain / area).mkdir(parents=True)
    store = Store(root)
    items = {}
    for name, (title, content, metadata) in DOCUMENTS.items():
        source = f"llm_wiki_knowledge/raw/{name}.md"
        (root / source).write_text(content, encoding="utf-8")
        item = store.submit(source, f"llm_wiki_knowledge/wiki/{name}.md", title, content, metadata)
        if name != "pending":
            store.decide(item["id"], "approve", "검색 시험용 합성 자료를 승인합니다.", item["revision"])
        items[name] = item
    return items


def ranking_metrics(ids, relevant, limit):
    hits = [position for position, id_ in enumerate(ids, 1) if id_ in relevant]
    ideal = sum(1 / math.log2(position + 1) for position in range(1, 1 + min(limit, len(relevant))))
    return {
        "hit": int(bool(hits)),
        "recall": len(hits) / len(relevant),
        "precision": len(hits) / limit,
        "reciprocal_rank": 1 / hits[0] if hits else 0,
        "ndcg": sum(1 / math.log2(position + 1) for position in hits) / ideal if ideal else 0,
    }


def benchmark(modes, limit, repeat):
    with TemporaryDirectory(prefix="wiki-search-benchmark-") as directory:
        report = {"corpus": "승인된 합성 문서", "documents": len(DOCUMENTS) - 1, "cases": len(CASES),
                  "limit": limit, "repeat": repeat, "modes": {}}
        for mode in dict.fromkeys(modes):
            root = Path(directory) / mode
            root.mkdir()
            items = prepare(root)
            search = Search(root, vectors=mode in {"vector", "hybrid"})
            start = perf_counter()
            first_text, _, first_filters = CASES[0]
            search.query(first_text, mode, first_filters, limit)
            first_ms = (perf_counter() - start) * 1000
            totals = Counter()
            effective = Counter()
            backend = Counter()
            timings = []
            limitations = set()
            for _ in range(repeat):
                for text, correct, filters in CASES:
                    start = perf_counter()
                    result = search.query(text, mode, filters, limit)
                    timings.append((perf_counter() - start) * 1000)
                    ids = [row["id"] for row in result["results"]]
                    if items["pending"]["id"] in ids:
                        raise RuntimeError("미승인 합성 문서가 검색 결과에 포함됐습니다.")
                    totals.update(ranking_metrics(ids, {items[name]["id"] for name in correct}, limit))
                    effective[result["mode"]] += 1
                    if result["vector_backend"]:
                        backend[result["vector_backend"]] += 1
                    limitations.update(result["limitations"])
            measured = len(timings)
            cache = root / ".wiki-runtime/search.sqlite3"
            rebuild_start = perf_counter()
            rebuilt = search.rebuild()
            report["modes"][mode] = {
                **{key: round(value / measured, 4) for key, value in totals.items()},
                "first_query_ms": round(first_ms, 2),
                "p50_ms": round(median(timings), 2),
                "p95_ms": round(sorted(timings)[math.ceil(measured * 0.95) - 1], 2),
                "effective_modes": dict(effective),
                "vector_backends": dict(backend),
                "limitations": sorted(limitations),
                "warm_rebuild_ms": round((perf_counter() - rebuild_start) * 1000, 2),
                "indexed_chunks": rebuilt["chunks"],
                "vector_cache_bytes": cache.stat().st_size if cache.exists() else 0,
            }
        try:
            import resource
        except ImportError:
            report["process_peak_rss_bytes"] = None
        else:
            peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            report["process_peak_rss_bytes"] = peak if sys.platform == "darwin" else peak * 1024
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=MODES, action="append", help="반복 지정 가능. 기본값은 모든 모드.")
    parser.add_argument("--limit", type=int, default=3, help="검색마다 평가할 상위 결과 수.")
    parser.add_argument("--repeat", type=int, default=1, help="합성 질의 집합의 실행 횟수.")
    args = parser.parse_args()
    if not 1 <= args.limit <= 100 or args.repeat < 1:
        parser.error("결과 수는 1–100, 반복 횟수는 1 이상이어야 합니다.")
    print(json.dumps(benchmark(args.mode or MODES, args.limit, args.repeat), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
