"""Vault 검색 의존성을 검사하고 요청 시 사용자별 환경에 설치한다."""
import argparse
import importlib.metadata as meta
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import venv

HOME = Path.home() / ".llm-wiki" / "search-v1"
MODEL = "BAAI/bge-m3"
MODEL_REVISION = "9a0624b896d81da7492a910ffa53731274b6cf3d"
MODEL_FILES = (
    "model.safetensors", "config.json", "config_sentence_transformers.json",
    "modules.json", "sentence_bert_config.json", "1_Pooling/config.json",
    "sentencepiece.bpe.model", "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json",
)
PACKAGES = ("sqlite-vec>=0.1.6,<0.2", "sentence-transformers>=3.4,<6", "torch>=2.6,<3")


def load_embedding_model(download=False):
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"
    from huggingface_hub import snapshot_download
    from sentence_transformers import SentenceTransformer

    path = Path(snapshot_download(
        repo_id=MODEL,
        revision=MODEL_REVISION,
        endpoint="https://huggingface.co",
        token=False,
        local_files_only=not download,
        allow_patterns=MODEL_FILES,
    ))
    if path.name != MODEL_REVISION or not all((path / name).is_file() for name in MODEL_FILES):
        raise RuntimeError("고정 리비전의 BGE-M3 설정과 safetensors가 로컬 캐시에 모두 필요합니다.")
    model = SentenceTransformer(
        str(path), local_files_only=True, trust_remote_code=False, token=False,
        model_kwargs={"use_safetensors": True},
    )
    model.max_seq_length = min(model.max_seq_length, 512)
    return model, path


def load_sqlite_vec(db):
    import sqlite_vec

    db.enable_load_extension(True)
    try:
        sqlite_vec.load(db)
    finally:
        db.enable_load_extension(False)


def diagnostic(download=False):
    result = {"python": sys.executable, "sqlite": sqlite3.sqlite_version}
    with sqlite3.connect(":memory:") as db:
        try:
            db.execute("CREATE VIRTUAL TABLE docs USING fts5(body)")
            db.execute("INSERT INTO docs VALUES ('검색 test')")
            assert db.execute("SELECT bm25(docs) FROM docs WHERE docs MATCH '검색'").fetchone()
            result["fts5"] = True
        except Exception as exc:
            result["fts5_error"] = str(exc)
        try:
            load_sqlite_vec(db)
            dist = db.execute("SELECT vec_distance_cosine('[1.0,0.0]', '[1.0,0.0]')").fetchone()[0]
            result["vector"] = abs(dist) < 1e-5
        except Exception as exc:
            result["vector_error"] = str(exc)
    try:
        model, path = load_embedding_model(download)
        vectors = model.encode(["침해사고 초기 대응", "incident response"], normalize_embeddings=True)
        result["model"] = bool(vectors.shape == (2, 1024) and all(0.99 < float(v @ v) < 1.01 for v in vectors))
        result["model_name"] = MODEL
        result["revision"] = path.name
        result["model_path"] = str(path)
    except Exception as exc:
        result["model_error"] = str(exc)
    result["versions"] = {d.name: d.version for d in meta.distributions()
                          if d.name.lower().replace("_", "-") in ("sqlite-vec", "sentence-transformers", "torch")}
    print(json.dumps(result, ensure_ascii=False))
    return 0 if all(result.get(k) for k in ("fts5", "vector", "model")) else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--probe", action="store_true")
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    if args.probe:
        return diagnostic(args.download)
    exe = HOME / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    def check(path, download=False):
        return subprocess.call([str(path), "-I", str(Path(__file__).resolve()), "--probe"] +
                               (["--download"] if download else []))
    for path in dict.fromkeys([exe, Path(sys.executable)]):
        if path.is_file() and check(path) == 0:
            return 0
    if not args.install:
        return 1
    if not hasattr(sqlite3.Connection, "enable_load_extension"):
        sys.exit("SQLite 확장 로딩을 지원하는 Python으로 다시 실행하세요.")
    if not exe.exists():
        venv.create(HOME, with_pip=True)
    cmd = [str(exe), "-I", "-m", "pip"]
    subprocess.run(cmd + ["install", "--only-binary=:all:", *PACKAGES], check=True)
    subprocess.run(cmd + ["check"], check=True)
    status = check(exe, True)
    if not status:
        (HOME / "installed.txt").write_bytes(subprocess.check_output(cmd + ["freeze"]))
    return status


if __name__ == "__main__":
    sys.exit(main())
