"""Contract tests for provider-neutral local task and usage records."""

import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import ValidationError


ROOT = Path(__file__).resolve().parents[1]


class TokenEfficiencySchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.task_schema = json.loads(
            (ROOT / "schemas" / "task-ledger.schema.json").read_text()
        )
        cls.usage_schema = json.loads(
            (ROOT / "schemas" / "usage-event.schema.json").read_text()
        )
        Draft202012Validator.check_schema(cls.task_schema)
        Draft202012Validator.check_schema(cls.usage_schema)

    def test_minimal_provider_neutral_task_record_is_valid(self):
        record = {
            "schema_version": 1,
            "task_id": "TASK-EXAMPLE-001",
            "milestone": "Milestone 2",
            "title": "Add a reusable task ledger",
            "status": "in_progress",
            "owner": "agent-example",
            "context_refs": ["README.md", "docs/token-efficiency.md#baseline"],
            "completed_work": [],
            "acceptance_criteria": ["Records validate offline"],
        }
        Draft202012Validator(self.task_schema, format_checker=FormatChecker()).validate(record)

    def test_task_record_rejects_raw_prompt_and_credential_fields(self):
        record = {
            "schema_version": 1,
            "task_id": "TASK-EXAMPLE-002",
            "milestone": "Milestone 2",
            "title": "Unsafe example",
            "status": "proposed",
            "owner": "agent-example",
            "context_refs": [],
            "completed_work": [],
            "acceptance_criteria": [],
        }
        validator = Draft202012Validator(self.task_schema, format_checker=FormatChecker())
        for field, value in (("prompt_text", "private prompt text"), ("api_key", "example-secret")):
            with self.subTest(field=field):
                with self.assertRaises(ValidationError):
                    validator.validate({**record, field: value})

    def test_usage_event_accepts_missing_provider_token_breakdown(self):
        event = {
            "schema_version": 1,
            "event_id": "EVENT-EXAMPLE-001",
            "task_id": "TASK-EXAMPLE-001",
            "occurred_at": "2026-12-16T12:00:00Z",
            "provider": "codex",
            "model": "model-example",
            "phase": "review",
            "token_usage": {"total": 100, "input": None, "output": None},
            "telemetry_source": "provider_reported",
            "result": "completed",
            "tool_calls": 2,
            "retries": 0,
        }
        Draft202012Validator(self.usage_schema, format_checker=FormatChecker()).validate(event)

    def test_usage_event_rejects_prompt_and_unknown_fields_or_negative_counts(self):
        event = {
            "schema_version": 1,
            "event_id": "EVENT-EXAMPLE-002",
            "task_id": "TASK-EXAMPLE-001",
            "occurred_at": "2026-12-16T12:00:00Z",
            "provider": "codex",
            "model": "model-example",
            "phase": "implementation",
            "token_usage": {"total": 1, "input": None, "output": None},
            "telemetry_source": "provider_reported",
            "result": "completed",
            "tool_calls": 0,
            "retries": 0,
        }
        validator = Draft202012Validator(self.usage_schema, format_checker=FormatChecker())
        for field, value in (("prompt", "private prompt text"), ("api_key", "example-secret")):
            with self.subTest(field=field):
                with self.assertRaises(ValidationError):
                    validator.validate({**event, field: value})
        with self.assertRaises(ValidationError):
            validator.validate({**event, "tool_calls": -1})


class CodexUsageAdapterTests(unittest.TestCase):
    def test_parses_cli_total_without_inventing_input_or_output_split(self):
        from scripts.token_usage import parse_codex_summary

        usage = parse_codex_summary("tokens used\n31,183\n")
        self.assertEqual(usage, {"total": 31183, "input": None, "output": None})

    def test_returns_none_when_codex_summary_is_absent_or_ambiguous(self):
        from scripts.token_usage import parse_codex_summary

        self.assertIsNone(parse_codex_summary("command completed"))
        self.assertIsNone(parse_codex_summary("tokens used\n1,000\ntokens used\n2,000"))


if __name__ == "__main__":
    unittest.main()
