import hashlib
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = ROOT / ".ops/scripts/vault_structure.py"
TEMPLATE = ROOT / "templates/vault"


class FrameworkTests(unittest.TestCase):
    def test_template_and_links(self):
        for path in ROOT.rglob("*.md"):
            parts = path.relative_to(ROOT).parts
            if set(parts) & {".git", ".wiki-runtime", ".venv", ".local", "node_modules"} or parts[:2] == (".ops", "aapf"):
                continue
            for link in re.findall(r"\]\(([^\n)]+)\)", path.read_text(encoding="utf-8")):
                link = link.split("#", 1)[0]
                if link and not re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:", link):
                    self.assertTrue((path.parent / unquote(link)).exists(), (path, link))
        for tool in (TEMPLATE / "system/tools").glob("*.py"):
            compile(tool.read_text(encoding="utf-8"), str(tool), "exec")
        with sqlite3.connect(":memory:") as database:
            database.execute("CREATE VIRTUAL TABLE sample USING fts5(content)")
            database.execute("INSERT INTO sample VALUES ('term')")
            self.assertEqual(database.execute("SELECT count(*) FROM sample WHERE sample MATCH 'term'").fetchone(), (1,))

    def test_create_validate_and_protect_existing(self):
        with TemporaryDirectory() as directory:
            vault = Path(directory) / "vault"
            subprocess.run([sys.executable, str(VALIDATOR), "create", str(vault)], check=True)
            self.assertEqual(
                {p.relative_to(TEMPLATE) for p in TEMPLATE.rglob("*") if p.is_file()},
                {p.relative_to(vault) for p in vault.rglob("*") if p.is_file()},
            )
            sentinel = vault / "whoami.md"
            sentinel.write_text("Private unchanged content", encoding="utf-8")
            refusal = subprocess.run([sys.executable, str(VALIDATOR), "create", str(vault)], capture_output=True)
            self.assertNotEqual(refusal.returncode, 0)
            subprocess.run([sys.executable, str(VALIDATOR), "check", str(vault)], check=True)
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "Private unchanged content")

    def test_raw_batch_success_bad_hash_and_out_of_scope(self):
        with TemporaryDirectory() as directory:
            vault = Path(directory) / "vault"
            subprocess.run([sys.executable, str(VALIDATOR), "create", str(vault)], check=True)
            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", str(vault), "-c", "user.name=Fixture", "-c", "user.email=fixture@example.org",
                     "-c", "commit.gpgSign=false", *args],
                    text=True,
                ).strip()

            git("init", "-q")
            git("add", ".")
            git("commit", "-qm", "baseline")
            base = git("rev-parse", "HEAD")
            raw = vault / "llm_wiki_project/raw/inbox/example-project/sample"
            raw.mkdir(parents=True)
            content = b"# Synthetic example\n"
            (raw / "sample.md").write_bytes(content)
            manifest = {"schema_version":1, "project":"example-project", "batch_id":"sample",
                        "source":{"locator":"fixture","revision":"1"},
                        "files":{"sample.md":hashlib.sha256(content).hexdigest()}}
            (raw / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            git("add", ".")
            git("commit", "-qm", "intake")
            probe = [sys.executable, "system/tools/check-raw-intake.py", "--project", "example-project", "--base", base]
            subprocess.run(probe, cwd=vault, check=True)
            (raw / "sample.md").write_bytes(b"Different bytes\n")
            git("add", ".")
            git("commit", "-qm", "invalid hash")
            self.assertNotEqual(subprocess.run(probe, cwd=vault, capture_output=True).returncode, 0)
            (vault / "log.md").write_text("Out of scope", encoding="utf-8")
            git("add", ".")
            git("commit", "-qm", "invalid scope")
            self.assertNotEqual(subprocess.run(probe, cwd=vault, capture_output=True).returncode, 0)


if __name__ == "__main__":
    unittest.main()
