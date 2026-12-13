"""Unit tests for a2a_card_capability_matcher."""
import io
import json
import unittest
from contextlib import redirect_stdout

from a2a_card_capability_matcher import (
    A2ACardError,
    A2ACardMatcher,
    TaskRequirement,
    parse_agent_card,
)
from a2a_card_capability_matcher.cli import main


class TestA2ACardCapabilityMatcher(unittest.TestCase):
    def test_ranking_and_disqualification(self) -> None:
        fast = parse_agent_card(
            {
                "name": "sql-agent-fast",
                "url": "https://sql1.example.com/a2a",
                "version": "1.0.0",
                "capabilities": {"streaming": True},
                "securitySchemes": {"bearer": {"type": "http"}},
                "security": [{"bearer": []}],
                "defaultInputModes": ["application/json"],
                "defaultOutputModes": ["application/json"],
                "slaLatencyMs": 100,
                "skills": [{"id": "nl2sql", "name": "SQL Query Builder", "tags": ["sql", "analytics"]}],
            }
        )
        slow = parse_agent_card(
            {
                "name": "sql-agent-slow",
                "url": "https://sql2.example.com/a2a",
                "version": "1.0.0",
                "capabilities": {"streaming": True},
                "defaultInputModes": ["application/json"],
                "defaultOutputModes": ["application/json"],
                "slaLatencyMs": 450,
                "skills": [{"id": "nl2sql", "name": "SQL Query Builder", "tags": ["sql", "analytics"]}],
            }
        )
        no_stream = parse_agent_card(
            {
                "name": "batch-agent",
                "url": "https://batch.example.com/a2a",
                "version": "1.0.0",
                "capabilities": {"streaming": False},
                "defaultInputModes": ["text/plain"],
                "defaultOutputModes": ["text/plain"],
                "slaLatencyMs": 50,
                "skills": [{"id": "sql-batch", "name": "SQL Batch", "tags": ["sql"]}],
            }
        )
        matcher = A2ACardMatcher([slow, no_stream, fast])
        report = matcher.rank(
            TaskRequirement(
                query="sql analytics",
                input_mode="application/json",
                output_mode="application/json",
                required_streaming=True,
                max_latency_ms=500,
            )
        )
        self.assertEqual([m.agent_name for m in report.matches], ["sql-agent-fast", "sql-agent-slow"])
        self.assertEqual(report.rejected[0].agent_name, "batch-agent")
        self.assertIn("streaming_unsupported", report.rejected[0].reasons)

    def test_invalid_card_rejects_undefined_security_and_http_remote(self) -> None:
        with self.assertRaises(A2ACardError):
            parse_agent_card(
                {
                    "name": "bad-http",
                    "url": "http://remote.example.com/a2a",
                    "version": "1.0",
                    "skills": [{"id": "s1", "name": "Skill"}],
                }
            )
        with self.assertRaises(A2ACardError) as sec_ctx:
            parse_agent_card(
                {
                    "name": "bad-sec",
                    "url": "https://ok.example.com/a2a",
                    "version": "1.0",
                    "securitySchemes": {},
                    "security": [{"missing_oauth": []}],
                    "skills": [{"id": "s1", "name": "Skill"}],
                }
            )
        self.assertEqual(sec_ctx.exception.code, "undefined_security_scheme")

    def test_cli(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["--query", "invoice tax", "--streaming"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["matches"][0]["agent_name"], "invoice-auditor-fast")
        self.assertEqual(data["rejected"][0]["agent_name"], "legacy-text-helper")


if __name__ == "__main__":
    unittest.main()
