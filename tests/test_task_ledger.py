"""Security and workflow tests for the local JSONL ledger CLI."""
import json
import io
import os
import stat
import subprocess
import tempfile
import unittest
from unittest import mock
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts import task_ledger


def init_repo(root):
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    (root / ".gitignore").write_text(".studioos/\n", encoding="utf-8")


def task_record():
    return {"schema_version": 1, "task_id": "TASK-FICTION-1", "milestone": "M1", "title": "Example", "status": "proposed", "owner": "agent-example", "context_refs": [], "completed_work": [], "acceptance_criteria": ["Works"]}


def usage_record():
    return {"schema_version": 1, "event_id": "EVENT-FICTION-1", "task_id": "TASK-FICTION-1", "occurred_at": "2026-12-15T12:00:00Z", "provider": "provider-example", "model": "model-example", "phase": "implementation", "token_usage": {"total": None, "input": None, "output": None}, "telemetry_source": "unavailable", "result": "completed", "tool_calls": 0, "retries": 0}


class TaskLedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "repo"
        self.root.mkdir()
        init_repo(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def invoke(self, *args):
        return task_ledger.main(list(args), repository_root=self.root)

    def input_file(self, record):
        path = Path(self.temp.name) / "record.json"
        path.write_text(json.dumps(record), encoding="utf-8")
        return path

    def test_append_validate_report_for_both_ledgers_and_restrict_modes(self):
        for kind, record in (("task", task_record()), ("usage", usage_record())):
            with self.subTest(kind=kind):
                path = self.input_file(record)
                self.assertEqual(self.invoke(kind, "append", "--input", str(path)), 0)
                self.assertEqual(self.invoke(kind, "validate"), 0)
                self.assertEqual(self.invoke(kind, "report"), 0)
        storage = self.root / ".studioos"
        self.assertEqual(stat.S_IMODE(storage.stat().st_mode), 0o700)
        for filename in ("tasks.jsonl", "usage-events.jsonl"):
            self.assertEqual(stat.S_IMODE((storage / filename).stat().st_mode), 0o600)

    def test_invalid_input_does_not_change_existing_ledger_and_errors_redact_values(self):
        self.invoke("task", "append", "--input", str(self.input_file(task_record())))
        path = self.root / ".studioos" / "tasks.jsonl"
        before = path.read_bytes()
        bad = {**task_record(), "title": "FICTIONAL-PRIVATE-VALUE", "unexpected": "another-secret"}
        errors = io.StringIO()
        with redirect_stderr(errors):
            result = self.invoke("task", "append", "--input", str(self.input_file(bad)))
        self.assertEqual(path.read_bytes(), before)
        self.assertNotEqual(result, 0)
        self.assertNotIn("FICTIONAL-PRIVATE-VALUE", errors.getvalue())
        self.assertNotIn("another-secret", errors.getvalue())

    def test_invalid_jsonl_reports_no_record_values(self):
        self.invoke("task", "append", "--input", str(self.input_file(task_record())))
        path = self.root / ".studioos" / "tasks.jsonl"
        path.write_text('{"title":"FICTIONAL-PRIVATE-VALUE"}\n', encoding="utf-8")
        path.chmod(0o600)
        errors = io.StringIO()
        with redirect_stderr(errors):
            result = self.invoke("task", "validate")
        self.assertNotEqual(result, 0)
        self.assertNotIn("FICTIONAL-PRIVATE-VALUE", errors.getvalue())

    def test_refuses_symlink_and_non_regular_targets(self):
        storage = self.root / ".studioos"
        storage.mkdir(mode=0o700)
        outside = Path(self.temp.name) / "outside"
        outside.write_text("keep", encoding="utf-8")
        (storage / "tasks.jsonl").symlink_to(outside)
        self.assertNotEqual(self.invoke("task", "append", "--input", str(self.input_file(task_record()))), 0)
        self.assertEqual(outside.read_text(encoding="utf-8"), "keep")

    def test_storage_symlink_and_unsafe_mode_fail_redacted_without_following(self):
        outside = Path(self.temp.name) / "outside-storage"
        outside.mkdir(mode=0o700)
        (outside / "tasks.jsonl").write_text("untouched", encoding="utf-8")
        (self.root / ".studioos").symlink_to(outside, target_is_directory=True)
        errors = io.StringIO()
        with redirect_stderr(errors):
            result = self.invoke("task", "validate")
        self.assertNotEqual(result, 0)
        self.assertNotIn("Traceback", errors.getvalue())
        self.assertNotIn(str(self.root), errors.getvalue())
        self.assertNotIn(str(outside), errors.getvalue())
        self.assertEqual((outside / "tasks.jsonl").read_text(encoding="utf-8"), "untouched")

        (self.root / ".studioos").unlink()
        storage = self.root / ".studioos"
        storage.mkdir(mode=0o700)
        storage.chmod(0o755)
        errors = io.StringIO()
        with redirect_stderr(errors):
            result = self.invoke("task", "validate")
        self.assertNotEqual(result, 0)
        self.assertNotIn("Traceback", errors.getvalue())
        self.assertNotIn(str(self.root), errors.getvalue())
        self.assertIn("mode 0700", errors.getvalue())

    def test_public_cli_has_no_repository_root_option(self):
        parser = task_ledger.build_parser()
        with self.assertRaises(SystemExit):
            parser.parse_args(["--root", str(self.root), "task", "validate"])

    def test_fails_closed_without_onofollow(self):
        with mock.patch.object(task_ledger.os, "O_NOFOLLOW", None, create=True):
            self.assertNotEqual(self.invoke("task", "validate"), 0)

    def test_append_accepts_stdin(self):
        with mock.patch.object(task_ledger.sys, "stdin", io.StringIO(json.dumps(task_record()))):
            self.assertEqual(self.invoke("task", "append", "--input", "-"), 0)

    def test_refuses_storage_when_not_git_ignored(self):
        (self.root / ".gitignore").write_text("", encoding="utf-8")
        errors = io.StringIO()
        with redirect_stderr(errors):
            result = self.invoke("task", "validate")
        self.assertNotEqual(result, 0)
        self.assertFalse((self.root / ".studioos").exists())
        self.assertNotIn(str(self.root), errors.getvalue())

    def test_refuses_storage_with_tracked_paths(self):
        storage = self.root / ".studioos"
        storage.mkdir()
        (storage / "tracked.txt").write_text("fictional", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "add", "-f", ".studioos/tracked.txt"], check=True)
        errors = io.StringIO()
        with redirect_stderr(errors):
            result = self.invoke("task", "validate")
        self.assertNotEqual(result, 0)
        self.assertNotIn("tracked.txt", errors.getvalue())

    def test_usage_report_sums_known_totals_and_counts_missing_totals(self):
        first = usage_record()
        first["token_usage"]["total"] = 40
        first["token_usage"].update(input=25, output=15)
        second = {**usage_record(), "event_id": "EVENT-FICTION-2", "result": "failed"}
        second["token_usage"]["total"] = 60
        second["token_usage"].update(input=35, output=25)
        third = {**usage_record(), "event_id": "EVENT-FICTION-3", "result": "blocked"}
        path = self.input_file(first)
        self.invoke("usage", "append", "--input", str(path))
        self.invoke("usage", "append", "--input", str(self.input_file(second)))
        self.invoke("usage", "append", "--input", str(self.input_file(third)))
        output = io.StringIO()
        with redirect_stdout(output):
            self.invoke("usage", "report")
        report = output.getvalue()
        self.assertIn("Total tokens reported: 100", report)
        self.assertIn("Events with unavailable total: 1", report)
        self.assertIn("Input tokens reported: 60", report)
        self.assertIn("Events with unavailable input: 1", report)
        self.assertIn("Output tokens reported: 40", report)
        self.assertIn("Events with unavailable output: 1", report)
        self.assertIn("Records: 3", report)
        self.assertIn("completed: 1", report)
        self.assertIn("failed: 1", report)
        self.assertIn("blocked: 1", report)

    def test_partial_append_failure_restores_original_file_size(self):
        self.invoke("task", "append", "--input", str(self.input_file(task_record())))
        path = self.root / ".studioos" / "tasks.jsonl"
        before = path.read_bytes()
        real_write = task_ledger.os.write
        calls = 0

        def partial_then_fail(fd, data):
            nonlocal calls
            calls += 1
            if calls == 1:
                return real_write(fd, data[:10])
            raise OSError("fictional disk failure")

        with mock.patch.object(task_ledger.os, "write", side_effect=partial_then_fail):
            self.assertNotEqual(self.invoke("task", "append", "--input", str(self.input_file(task_record()))), 0)
        self.assertEqual(path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
