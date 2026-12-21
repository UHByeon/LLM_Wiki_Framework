import importlib.util
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
POLICY = json.loads((ROOT / ".ops/hooks/policy.json").read_text())


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / ".ops/hooks" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class HookTests(unittest.TestCase):
    def test_retry_deduplication_and_restore(self):
        hooks = load("dispatcher")
        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            event = {"hook_event_name":"SessionStart","session_id":"test-session","cwd":str(root),"prompt":"secret"}
            self.assertIn("hookSpecificOutput", hooks.dispatch(event, root, POLICY))
            self.assertEqual(hooks.dispatch(event, root, POLICY), {})
            hooks.dispatch(dict(event, hook_event_name="Stop"), root, POLICY)
            with sqlite3.connect(root / ".wiki-runtime/aapf-events.sqlite3") as store:
                self.assertEqual(store.execute("SELECT count(*) FROM events").fetchone()[0], 2)
                self.assertFalse(any("secret" in str(value) for value in store.execute("SELECT * FROM events")))

    def test_workspace_and_bad_event(self):
        hooks = load("dispatcher")
        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            with self.assertRaises(ValueError):
                hooks.dispatch({"hook_event_name":"PreToolUse","session_id":"demo","cwd":str(root.parent)}, root, POLICY)
            with self.assertRaises(ValueError):
                hooks.dispatch({}, root, POLICY)

    def test_cumulative_usage_uses_latest_and_does_not_add_reasoning(self):
        usage = load("usage")
        with TemporaryDirectory() as folder:
            transcript = Path(folder) / "fixture.jsonl"
            rows = [{"type":"event_msg","payload":{"type":"token_count","info":{"total_token_usage":{
                      "total_tokens": value, "output_tokens": 5, "reasoning_output_tokens": 3}}}} for value in (12, 23)]
            transcript.write_text("\n".join(map(json.dumps, rows)))
            result = usage.summarize(transcript)
            self.assertEqual(result["cumulative_tokens"]["total_tokens"], 23)
            self.assertEqual(result["token_count_rows"], 2)
