"""Device setup uses only isolated, synthetic Vaults and user profiles."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / ".ops/scripts/vault_structure.py"
DOCTOR = Path("system/tools/doctor.py")


def snapshot(folder):
    return {p.relative_to(folder): p.read_bytes() if p.is_file() else None
            for p in folder.rglob("*")}


class DevicePathsTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.home = self.base / "home"
        self.home.mkdir()
        self.raw = self.base / "외장 SSD 원본"
        self.vault = self.base / "지식 볼트"

    def cli(self, *args, tool=TOOL, answers="", code=0):
        env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home), PYTHONUTF8="1")
        result = subprocess.run(
            [sys.executable, "-B", str(tool), *args], cwd=self.base,
            input=answers, capture_output=True, encoding="utf-8", env=env, timeout=15,
        )
        self.assertEqual(result.returncode, code, (result.stdout, result.stderr))
        return result.stdout

    def first_run(self):
        return self.cli(answers=f"{self.raw}\n{self.vault}\n예\n")

    def test_prompts_new_vault_and_reuse(self):
        self.cli("paths", code=2)
        self.assertFalse(list(self.home.rglob("*")))
        prompts = self.first_run()
        self.assertIn("RawStore", prompts)
        self.assertIn("KnowledgeVault", prompts)
        self.assertTrue(self.raw.is_dir())
        self.assertEqual(snapshot(self.vault), snapshot(ROOT / "templates/vault"))
        expected = {"rawstore": str(self.raw), "knowledge_vault": str(self.vault)}
        for tool in (TOOL, self.vault / DOCTOR):
            self.assertEqual(json.loads(self.cli("paths", tool=tool)), expected)
            self.assertEqual(json.loads(self.cli("setup", tool=tool)), expected)
        self.assertIn("python_sqlite", json.loads(self.cli(tool=self.vault / DOCTOR)))
        config, = self.home.rglob("paths-*.json")
        if os.name == "posix":
            self.assertEqual(config.stat().st_mode & 0o077, 0)

    def test_existing_tree_including_custom_and_empty_directories(self):
        self.cli("create", str(self.vault))
        (self.vault / "llm_wiki_knowledge/raw/연구").mkdir()
        (self.vault / "llm_wiki_project/project/기존").mkdir()
        (self.vault / "whoami.md").write_text("기존 내용", encoding="utf-8")
        self.raw.mkdir()
        (self.raw / "source.pdf").write_bytes(b"sample")
        before = snapshot(self.vault), snapshot(self.raw)
        self.cli("setup", "--vault", str(self.vault), "--rawstore", str(self.raw))
        self.assertEqual(before, (snapshot(self.vault), snapshot(self.raw)))
        self.cli("check", str(self.vault))

    def test_new_location_and_new_user(self):
        self.first_run()
        clone = self.base / "relocated"
        shutil.copytree(self.vault, clone)
        self.cli("paths", tool=clone / DOCTOR, code=2)
        self.assertIn("KnowledgeVault", self.cli("setup", answers=f"{self.raw}\n\n", tool=clone / DOCTOR))
        self.assertEqual(json.loads(self.cli("paths", tool=clone / DOCTOR))["knowledge_vault"], str(clone))
        self.home = self.base / "new-user"
        self.cli("paths", code=2)
        self.cli("paths", tool=clone / DOCTOR, code=2)
        prompts = self.cli("setup", answers=f"{self.raw}\n{self.vault}\n")
        self.assertIn("RawStore", prompts)
        self.assertIn("KnowledgeVault", prompts)

    def test_other_framework_checkout_and_overlapping_previous_raw(self):
        self.first_run()
        other = self.base / "other-framework"
        for rel in (".ops/scripts/vault_structure.py", "templates/vault/system/tools/doctor.py",
                    "schemas/vault-structure.json"):
            (other / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / rel, other / rel)
        tool = other / ".ops/scripts/vault_structure.py"
        self.cli("paths", tool=tool, code=2)
        prompts = self.cli("setup", tool=tool, answers=f"{self.raw}\n{self.vault}\n")
        self.assertIn("RawStore", prompts)
        self.assertIn("KnowledgeVault", prompts)
        self.cli("setup", "--rawstore", str(self.base / "second-raw"), "--vault",
                 str(self.raw / "nested"), "--create-missing", code=1)
        self.assertFalse((self.raw / "nested").exists())

    def test_standalone_version_and_ignore_policy(self):
        self.first_run()
        config = snapshot(self.home)
        for relative in (".gitignore", "system/vault-structure-version.txt"):
            file = self.vault / relative
            original = file.read_bytes()
            file.write_text("changed", encoding="utf-8")
            self.cli("setup", tool=self.vault / DOCTOR, code=1)
            self.assertEqual(file.read_bytes(), b"changed")
            file.write_bytes(original)
        self.assertEqual(snapshot(self.home), config)

    def test_disconnected_ssd_cancel_and_reconfigure(self):
        self.first_run()
        prior = snapshot(self.home)
        new = self.raw.rename(self.base / "replacement")
        self.cli("setup", code=2)
        self.assertFalse(self.raw.exists())
        self.cli("setup", "--reconfigure", answers=str(new) + "\n", code=2)
        self.cli("setup", "--reconfigure", answers=f"{self.raw}\n{self.vault}\nn\n", code=2)
        self.assertEqual(snapshot(self.home), prior)
        self.assertFalse(self.raw.exists())
        self.cli("setup", "--reconfigure", answers=f"{new}\n{self.vault}\n")
        self.assertEqual(json.loads(self.cli("paths", tool=self.vault / DOCTOR))["rawstore"], str(new))

    def test_invalid_targets_do_not_write(self):
        self.vault.mkdir()
        (self.vault / "custom.txt").write_bytes(b"keep")
        before = snapshot(self.vault)
        for raw, vault in [(self.raw, self.vault), (self.raw, self.raw), (self.raw, self.raw / "nested"),
                           (self.raw / "nested", self.raw), (self.raw, ROOT / "templates/vault"),
                           (self.base / "missing/raw", self.base / "other")]:
            self.cli("setup", "--rawstore", str(raw), "--vault", str(vault), "--create-missing", code=1)
        self.assertEqual(snapshot(self.vault), before)
        self.assertFalse(self.raw.exists())
        self.assertFalse(list(self.home.rglob("*")))

    def test_raw_in_git_and_symlink_alias(self):
        self.first_run()
        git_root = self.base / "other-repo"
        (git_root / ".git").mkdir(parents=True)
        self.cli("setup", "--rawstore", str(git_root), "--vault", str(self.vault), code=1)
        if os.name == "posix":
            alias = self.base / "alias"
            alias.symlink_to(self.vault, target_is_directory=True)
            self.cli("setup", "--rawstore", str(alias / "raw"), "--vault", str(self.vault), code=1)
        self.assertEqual(json.loads(self.cli("paths"))["rawstore"], str(self.raw))
