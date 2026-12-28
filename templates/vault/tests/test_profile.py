from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
import unittest


sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"system/tools"))
ops = runpy.run_path(str(Path(__file__).resolve().parents[1] / "system/tools/wiki_profile.py"))
read_profile = ops["read_profile"]
update_profile = ops["update_profile"]


class ProfileTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "system").mkdir()
        (self.root / ".gitignore").write_text(".wiki-runtime/\n")
        (self.root / "system/vault-structure-version.txt").write_text("1.0.0\n")
        (self.root / "system/projects.json").write_text('{"projects": {}}\n')
        (self.root / "whoami.md").write_text("기존 운영자 프로필\n", encoding="utf-8")

    def test_partial_profile_keeps_existing_values_and_files(self):
        self.assertEqual(read_profile(self.root)["status"], "unstarted")
        self.assertFalse((self.root / ".wiki-runtime").exists())
        profile = update_profile(self.root, {"goals": ["학습 기록"], "preferences": {
            "language": "한국어", "detail": "요약",
        }})
        self.assertEqual(profile["status"], "partial")
        self.assertEqual(profile["missing"], ["projects", "scope"])
        profile = update_profile(self.root, {"projects": ["example-project"], "scope": ["승인한 원본만"],
                                             "preferences": {"detail": "근거 포함"}})
        self.assertEqual(profile["status"], "configured")
        self.assertEqual(profile["profile"]["goals"], ["학습 기록"])
        self.assertEqual(profile["profile"]["preferences"], {"language": "한국어", "detail": "근거 포함"})
        self.assertEqual(read_profile(self.root), profile)
        self.assertEqual((self.root / "whoami.md").read_text(), "기존 운영자 프로필\n")
        self.assertEqual((self.root / "system/projects.json").read_text(), '{"projects": {}}\n')

    def test_unknown_auth_settings_do_not_create_state(self):
        for patch in ({"access_token": "fixture"}, {"preferences": {"connector_secret": "fixture"}},
                      {"projects": ["../private"]}, {"scope": "all"}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                update_profile(self.root, patch)
        self.assertFalse((self.root / ".wiki-runtime").exists())

    def test_explicit_clear_does_not_delete_other_fields(self):
        update_profile(self.root, {"goals": ["목표"], "preferences": {"language": "한국어", "detail": "요약"}})
        state = update_profile(self.root, {"goals": [], "preferences": {"detail": None}})
        self.assertEqual(state["profile"], {"goals": [], "preferences": {"language": "한국어"}})
        self.assertIn("goals", state["missing"])

    def test_linked_runtime_is_refused(self):
        outside = TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        (self.root / ".wiki-runtime").symlink_to(outside.name, target_is_directory=True)
        with self.assertRaises(ValueError):
            update_profile(self.root, {"goals": ["목표"]})
        self.assertEqual(list(Path(outside.name).iterdir()), [])
