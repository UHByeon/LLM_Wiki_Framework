import json
from pathlib import Path
import runpy
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]
ops = runpy.run_path(str(ROOT / ".ops/scripts/vault_update.py"))
update = ops["update"]
rollback = ops["rollback"]
UpdateError = ops["UpdateError"]


class VaultUpdateTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        base = Path(folder.name)
        self.framework = base / "framework"
        self.template = self.framework / "templates/vault"
        self.vault = base / "vault"
        self.outside = base / "outside.md"
        self.outside.write_text("별도 파일", encoding="utf-8")
        self.write(self.template, ".gitignore", ".wiki-runtime/\n")
        self.write(self.template, "system/vault-structure-version.txt", "1.0.0\n")
        self.write(self.template, "system/wiki-version.txt", "1.0.0\n")
        self.write(self.template, "system/tools/doctor.py", "# 이전 기본 파일\n")
        self.write(self.template, "system/setup.md", "이전에 배포한 문서\n")
        self.write(self.template, "README.md", "이전 안내\n")
        self.write(self.template, "whoami.md", "초기 양식\n")
        self.write(self.template, "system/projects.json", "{}\n")
        for domain in ("llm_wiki_knowledge", "llm_wiki_project"):
            for area in ("raw", "wiki", "project"):
                (self.template / domain / area).mkdir(parents=True)
        self.git("init", "-q")
        self.git("add", ".")
        self.git("commit", "-qm", "baseline")
        self.before = self.git("rev-parse", "HEAD").strip()
        shutil.copytree(self.template, self.vault)
        self.write(self.template, "system/wiki-version.txt", "1.1.0\n")
        self.write(self.template, "system/tools/doctor.py", "# 새로운 기본 파일\n")
        self.write(self.template, "system/setup.md", "새로운 배포 문서\n")
        self.write(self.template, "README.md", "새로운 안내\n")
        self.write(self.template, "system/tools/dashboard/index.html", "<main>새 화면</main>\n")
        self.write(self.template, "whoami.md", "새 프로필 양식\n")
        self.write(self.template, "system/projects.json", '{"new-project": true}\n')

    def write(self, root, path, data):
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(data, encoding="utf-8")

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-C", str(self.framework), "-c", "user.name=Fixture",
             "-c", "user.email=fixture@example.org", "-c", "commit.gpgSign=false", *args],
            text=True,
        )

    def results(self, report):
        return {item["path"]: item["status"] for item in report["changes"]}

    def test_preview_then_update_only_matching_framework_files(self):
        self.write(self.vault, "system/tools/doctor.py", "# 운영자 수정\n")
        self.write(self.vault, "whoami.md", "비공개 운영자 설정\n")
        self.write(self.vault, "system/projects.json", '{"private-project": true}\n')
        self.write(self.vault, "llm_wiki_knowledge/wiki/user.md", "비공개 자료\n")
        (self.vault / "system/setup.md").unlink()
        preview = update(self.vault, self.before, framework=self.framework)
        expected = {
            "README.md": "ready", "system/setup.md": "customized", "system/tools/doctor.py": "customized",
            "system/tools/dashboard/index.html": "ready", "system/wiki-version.txt": "retained",
        }
        self.assertEqual(self.results(preview), expected)
        self.assertFalse((self.vault / ".wiki-runtime").exists())
        self.assertEqual((self.vault / "README.md").read_text(), "이전 안내\n")

        report = update(self.vault, self.before, apply=True, framework=self.framework)
        self.assertEqual(self.results(report), expected | {"README.md": "applied", "system/tools/dashboard/index.html": "applied"})
        self.assertEqual((self.vault / "system/tools/doctor.py").read_text(), "# 운영자 수정\n")
        self.assertFalse((self.vault / "system/setup.md").exists())
        self.assertEqual((self.vault / "system/wiki-version.txt").read_text(), "1.0.0\n")
        self.assertEqual((self.vault / "whoami.md").read_text(), "비공개 운영자 설정\n")
        self.assertEqual((self.vault / "system/projects.json").read_text(), '{"private-project": true}\n')
        self.assertEqual((self.vault / "llm_wiki_knowledge/wiki/user.md").read_text(), "비공개 자료\n")
        journal = self.vault / ".wiki-runtime/vault-updates" / report["update_id"]
        self.assertEqual((journal / "before/README.md").read_text(), "이전 안내\n")

    def test_rollback_does_not_overwrite_new_user_changes(self):
        report = update(self.vault, self.before, apply=True, framework=self.framework)
        self.assertEqual((self.vault / "system/wiki-version.txt").read_text(), "1.1.0\n")
        self.write(self.vault, "README.md", "배포 뒤 운영자 수정\n")
        recover = rollback(self.vault, report["update_id"], framework=self.framework)
        self.assertEqual(self.results(recover)["README.md"], "customized")
        self.assertEqual(self.results(recover)["system/tools/dashboard/index.html"], "ready")
        self.assertTrue((self.vault / "system/tools/dashboard/index.html").is_file())

        recover = rollback(self.vault, report["update_id"], apply=True, framework=self.framework)
        self.assertEqual(self.results(recover)["system/setup.md"], "rolled_back")
        self.assertEqual((self.vault / "system/setup.md").read_text(), "이전에 배포한 문서\n")
        self.assertEqual((self.vault / "README.md").read_text(), "배포 뒤 운영자 수정\n")
        self.assertFalse((self.vault / "system/tools/dashboard/index.html").exists())

    def test_symlink_paths_and_wrong_structure_are_refused(self):
        (self.vault / "README.md").unlink()
        (self.vault / "README.md").symlink_to(self.outside)
        report = update(self.vault, self.before, apply=True, framework=self.framework)
        self.assertEqual(self.results(report)["README.md"], "unsafe")
        self.assertEqual(self.outside.read_text(), "별도 파일")
        self.write(self.vault, "system/vault-structure-version.txt", "9.9.9\n")
        with self.assertRaises(UpdateError):
            update(self.vault, self.before, framework=self.framework)

    def test_invalid_rollback_manifest_is_refused_before_any_write(self):
        report = update(self.vault, self.before, apply=True, framework=self.framework)
        receipt = self.vault / ".wiki-runtime/vault-updates" / report["update_id"] / "manifest.json"
        manifest = json.loads(receipt.read_text())
        manifest["operations"][-1]["path"] = "whoami.md"
        receipt.write_text(json.dumps(manifest))
        with self.assertRaises(UpdateError):
            rollback(self.vault, report["update_id"], apply=True, framework=self.framework)
        self.assertEqual((self.vault / "README.md").read_text(), "새로운 안내\n")
