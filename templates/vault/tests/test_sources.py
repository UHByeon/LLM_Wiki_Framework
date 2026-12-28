from contextlib import closing
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


TOOLS = Path(__file__).resolve().parents[1] / "system/tools"
sys.path.insert(0, str(TOOLS))
from wiki_intake import Intake
from wiki_sources import receive_export, scope_key


ROOT = "llm_wiki_knowledge/raw"
PAGE = "01234567-89ab-cdef-0123-456789abcdef"
VIDEO = "A1b2C3d4E5f"
BYTES = b"# Synthetic source fixture\n"
HASH = hashlib.sha256(BYTES).hexdigest()
BLOB = hashlib.sha1(f"blob {len(BYTES)}\0".encode() + BYTES).hexdigest()


def export(scope, items, previous=None, cursor="saved-1"):
    return {
        "scope": scope,
        "previous": previous,
        "cursor": cursor,
        "complete": True,
        "pages": [{"token": None, "next": None, "items": items}],
    }


class SourceAdapterTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        (self.root / "system").mkdir()
        (self.root / "system/vault-structure-version.txt").write_text("1.0.0\n", encoding="utf-8")
        (self.root / ".gitignore").write_text(".wiki-runtime/\n", encoding="utf-8")
        self.intake = Intake(self.root)

    def mirror(self, name, filename="sample.md"):
        base = f"{ROOT}/{name}"
        target = self.root / base / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(BYTES)
        return base, target.relative_to(self.root).as_posix()

    def fixtures(self):
        return {
            "gmail": (
                {"mailbox": "demo", "label_id": "Label_1", "start_ms": 100, "end_ms": 200},
                {"mailbox": "demo", "message_id": "msg-1", "history_id": "20", "label_ids": ["Label_1"],
                 "internal_date_ms": "150"}, "demo:msg-1", "20",
            ),
            "drive": (
                {"folder_id": "demo-folder"},
                {"file_id": "demo-file", "version": 52, "parents": ["demo-folder"]}, "demo-file", "52",
            ),
            "github": (
                {"repository": "Example/Docs", "path_prefix": "guide"},
                {"repository": "example/docs", "repo_path": "guide/start.md", "blob_sha": BLOB},
                "example/docs:guide/start.md", BLOB,
            ),
            "notion": (
                {"page_id": PAGE},
                {"page_id": PAGE.replace("-", ""), "last_edited_time": "2026-12-23T09:10:12+09:00"},
                PAGE, "2026-12-23T00:10:12.000000+00:00",
            ),
            "zotero": (
                {"library_type": "group", "library_id": 12, "collection_key": "C1234567"},
                {"library_type": "group", "library_id": "12", "item_key": "I1234567",
                 "version": 7, "collections": ["C1234567"]}, "group:12:I1234567", "7",
            ),
            "youtube": (
                {"video_id": VIDEO, "language": "ko-KR"},
                {"video_id": VIDEO, "language": "ko-kr", "caption_id": "caption-1", "etag": '"etag-4"'},
                f"{VIDEO}:ko-kr:caption-1", "etag-4",
            ),
            "pdf": (
                {"document_id": "demo-pdf", "page_start": 2, "page_end": 5},
                {"document_id": "demo-pdf", "page_start": 2, "page_end": 3, "sha256": HASH},
                "demo-pdf:2-3", HASH,
            ),
            "local": ({}, {"sha256": HASH}, f"{ROOT}/local/sample.md", HASH),
        }

    def setup_fixture(self, name):
        expected_scope, item, stable, revision = self.fixtures()[name]
        base, path = self.mirror(name, "sample.pdf" if name == "pdf" else "sample.md")
        scope = expected_scope | {"mirror_root": base}
        item = item | {"path": path}
        self.intake.configure(name, scope_key(name, scope), True)
        return scope, item, stable, revision

    def state(self, name, scope):
        with closing(self.intake.connect()) as db:
            return db.execute("SELECT * FROM source WHERE name=? AND scope=?", (name, scope_key(name, scope))).fetchone()

    def test_eight_sources_normalize_and_receive(self):
        for name in self.fixtures():
            with self.subTest(source=name):
                scope, item, stable, revision = self.setup_fixture(name)
                with patch.object(self.intake, "receive", wraps=self.intake.receive) as receive:
                    result = receive_export(self.intake, name, scope, export(scope, [item]))
                self.assertEqual(result["received"], 1)
                self.assertEqual(result["connection"], "local" if name in ("pdf", "local") else "not_connected")
                row = receive.call_args.args[2][0]
                self.assertEqual((row["id"], row["revision"], row["path"]), (stable, revision, item["path"]))
                self.assertEqual(row["source_location"], stable)
                if name in ("github", "pdf", "local"):
                    self.assertEqual(row["expected_hash"], HASH)
                if name == "pdf":
                    self.assertEqual((row["page_start"], row["page_end"]), (2, 3))
                self.assertEqual(self.state(name, scope)["cursor"], "saved-1")

    def test_pagination_is_atomic_and_deduplicates_identical_versions(self):
        scope, item, _, _ = self.setup_fixture("gmail")
        payload = export(scope, [item])
        payload["pages"][0]["next"] = "page-2"
        with self.assertRaises(ValueError):
            receive_export(self.intake, "gmail", scope, payload)
        self.assertIsNone(self.state("gmail", scope)["cursor"])
        payload["pages"].append({"token": "incorrect", "next": None, "items": [item]})
        with self.assertRaises(ValueError):
            receive_export(self.intake, "gmail", scope, payload)
        self.assertEqual(self.intake.state()["counts"], {})
        payload["pages"][-1]["token"] = "page-2"
        self.assertEqual(receive_export(self.intake, "gmail", scope, payload)["received"], 1)
        with self.assertRaises(ValueError):
            receive_export(self.intake, "gmail", scope, payload)
        self.assertEqual(self.state("gmail", scope)["cursor"], "saved-1")
        completed = export(scope, [item | {"history_id": "21"}], previous="saved-1", cursor="saved-2")
        self.assertEqual(receive_export(self.intake, "gmail", scope, completed)["received"], 1)
        self.assertEqual(self.state("gmail", scope)["cursor"], "saved-2")

    def test_all_adapters_reject_out_of_scope_items(self):
        wrong = {
            "gmail": {"internal_date_ms": "200"},
            "drive": {"parents": ["other-folder"]},
            "github": {"repo_path": "guide-outside/start.md"},
            "notion": {"page_id": "fedcba98-7654-3210-fedc-ba9876543210"},
            "zotero": {"collections": ["D1234567"]},
            "youtube": {"language": "en"},
            "pdf": {"page_end": 6},
            "local": {"path": f"{ROOT}/outside-scope/source.md"},
        }
        for name, fields in wrong.items():
            with self.subTest(source=name):
                scope, item, _, _ = self.setup_fixture(name)
                with self.assertRaisesRegex(ValueError, "범위를 벗어난"):
                    receive_export(self.intake, name, scope, export(scope, [item | fields]))
                self.assertIsNone(self.state(name, scope)["cursor"])

    def test_mismatch_disabled_scope_and_conflicting_versions_are_rejected(self):
        scope, item, _, _ = self.setup_fixture("drive")
        with self.assertRaisesRegex(ValueError, "범위를 벗어난"):
            receive_export(self.intake, "drive", scope, export(scope | {"folder_id": "other"}, [item]))
        with self.assertRaisesRegex(ValueError, "서로 다른 버전"):
            receive_export(self.intake, "drive", scope, export(scope, [item, item | {"version": 53}]))
        self.intake.configure("drive", scope_key("drive", scope), False)
        with patch("wiki_sources.raw_file") as file_read:
            with self.assertRaisesRegex(ValueError, "활성화한"):
                receive_export(self.intake, "drive", scope, export(scope, [item]))
        file_read.assert_not_called()
        self.assertIsNone(self.state("drive", scope)["cursor"])

    def test_input_rejects_credentials_payload_fields_path_escape_and_symlinks(self):
        scope, item, _, _ = self.setup_fixture("local")
        for key in ("access_token", "actor", "body", "readable", "approved"):
            with self.subTest(field=key), self.assertRaisesRegex(ValueError, "접수 필드"):
                receive_export(self.intake, "local", scope, export(scope, [item | {key: "untrusted"}]))
        with self.assertRaisesRegex(ValueError, "내보내기 형식"):
            receive_export(self.intake, "local", scope, export(scope, [item]) | {"authorization": "invalid"})
        escaped = scope["mirror_root"] + "/../sample.md"
        with self.assertRaisesRegex(ValueError, "상대 경로"):
            receive_export(self.intake, "local", scope, export(scope, [item | {"path": escaped}]))
        symlink = scope["mirror_root"] + "/linked.md"
        (self.root / symlink).symlink_to(self.root / item["path"])
        with self.assertRaisesRegex(ValueError, "심볼릭"):
            receive_export(self.intake, "local", scope, export(scope, [item | {"path": symlink}]))
        self.assertEqual(self.intake.state()["counts"], {})

    def test_mirror_bytes_must_match_declared_hashes(self):
        for name in ("github", "pdf", "local"):
            with self.subTest(source=name):
                scope, item, _, _ = self.setup_fixture(name)
                (self.root / item["path"]).write_text("바뀐 합성 자료", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "일치하지 않습니다"):
                    receive_export(self.intake, name, scope, export(scope, [item]))
                self.assertIsNone(self.state(name, scope)["cursor"])

    def test_direct_receive_cannot_bypass_structured_or_plain_scope(self):
        for name in ("pdf", "local", "drive"):
            with self.subTest(source=name):
                scope, item, stable, revision = self.setup_fixture(name)
                unsafe = dict(id=stable, revision=revision, path=item["path"])
                if name == "pdf":
                    unsafe.update(id="demo-pdf:1-1", page_start=1, page_end=1)
                with self.assertRaises(ValueError):
                    self.intake.receive(name, scope_key(name, scope), [unsafe], None, "bypass", complete=True)
                self.assertIsNone(self.state(name, scope)["cursor"])
                self.assertEqual(receive_export(self.intake, name, scope, export(scope, [item]))["received"], 1)
        base, _ = self.mirror("allowed")
        _, outside = self.mirror("outside")
        self.intake.configure("local", base, True)
        with self.assertRaises(ValueError):
            self.intake.receive("local", base, [dict(id=outside, revision=HASH, path=outside)],
                                None, "bypass", complete=True)

    def test_unverified_legacy_structured_row_cannot_be_proposed(self):
        from wiki_store import Store, StoreError
        scope, item, _, _ = self.setup_fixture("local")
        receive_export(self.intake, "local", scope, export(scope, [item]))
        with self.intake.transaction() as db:
            db.execute("UPDATE queue SET attributes='{}'")
        row = self.intake.claim()
        with self.assertRaises(ValueError):
            self.intake.propose(row)
        with self.assertRaises(StoreError):
            Store(self.root).submit(item["path"], "llm_wiki_knowledge/wiki/test.md",
                                    "title", "draft", intake_id=row["id"])

    def test_cli_accepts_json_and_rejects_duplicate_keys(self):
        scope, item, _, _ = self.setup_fixture("notion")
        args = [sys.executable, "-B", str(TOOLS / "wiki_sources.py"), "--vault", str(self.root),
                "notion", "--scope", json.dumps(scope)]
        payload = json.dumps(export(scope, [item]))
        duplicated = payload.replace('"complete": true', '"complete": false, "complete": true')
        ambiguous = subprocess.run(args, input=duplicated, capture_output=True, text=True)
        self.assertEqual(ambiguous.returncode, 1, ambiguous.stdout)
        self.assertIn("같은 필드", ambiguous.stderr)
        accepted = subprocess.run(args, input=payload, capture_output=True, text=True)
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        self.assertEqual(json.loads(accepted.stdout),
                         {"received": 1, "complete": True, "mode": "connector-export", "connection": "not_connected"})


if __name__ == "__main__":
    unittest.main()
