"""Probe without downloading. --install provisions an isolated per-user search runtime."""
import argparse
import importlib.metadata as meta
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import venv

HOME = Path.home() / ".llm-wiki" / "search-v1"
MODEL = "BAAI/bge-m3"
PACKAGES = ("sqlite-vec>=0.1.6,<0.2", "sentence-transformers>=3.4,<6", "torch>=2.6,<3")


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
            import sqlite_vec
            db.enable_load_extension(True)
            try:
                sqlite_vec.load(db)
            finally:
                db.enable_load_extension(False)
            dist = db.execute("SELECT vec_distance_cosine('[1.0,0.0]', '[1.0,0.0]')").fetchone()[0]
            result["vector"] = abs(dist) < 1e-5
        except Exception as exc:
            result["vector_error"] = str(exc)
    try:
        from sentence_transformers import SentenceTransformer
        model = SentenceTransformer(MODEL, local_files_only=not download,
                                    trust_remote_code=False, model_kwargs={"use_safetensors": True})
        vectors = model.encode(["침해사고 초기 대응", "incident response"], normalize_embeddings=True)
        result["model"] = bool(vectors.shape == (2, 1024) and all(0.99 < float(v @ v) < 1.01 for v in vectors))
        result["model_name"] = MODEL
        result["revision"] = getattr(model[0].auto_model.config, "_commit_hash", None)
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
        sys.exit("Use a Python build with SQLite loadable extensions, then retry.")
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
