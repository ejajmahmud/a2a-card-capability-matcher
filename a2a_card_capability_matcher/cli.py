"""CLI entrypoint for a2a-card-capability-matcher."""
import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from .core import A2ACardError, A2ACardMatcher, TaskRequirement, parse_agent_card


DEMO_CARDS = [
    {
        "name": "invoice-auditor-fast",
        "url": "https://invoices.agents.example.com/a2a",
        "version": "1.2.0",
        "capabilities": {"streaming": True, "pushNotifications": False},
        "securitySchemes": {"oauth": {"type": "oauth2"}},
        "security": [{"oauth": ["billing:read"]}],
        "defaultInputModes": ["application/json"],
        "defaultOutputModes": ["application/json"],
        "slaLatencyMs": 180,
        "skills": [
            {"id": "invoice-tax-audit", "name": "Invoice Tax Audit", "tags": ["invoice", "tax", "billing"]}
        ],
    },
    {
        "name": "legacy-text-helper",
        "url": "https://text.agents.example.com/a2a",
        "version": "0.9.0",
        "capabilities": {"streaming": False},
        "defaultInputModes": ["text/plain"],
        "defaultOutputModes": ["text/plain"],
        "slaLatencyMs": 950,
        "skills": [{"id": "summarize", "name": "Text Summarizer", "tags": ["summary", "text"]}],
    },
]


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="a2a-card-capability-matcher",
        description="Parse A2A /.well-known/agent.json cards and rank delegation candidates.",
    )
    parser.add_argument("--cards-file", default=None, help="Path to JSON array of A2A agent cards")
    parser.add_argument("--query", default="invoice tax audit", help="Task query keywords")
    parser.add_argument("--input-mode", default="application/json", help="Required input MIME type")
    parser.add_argument("--output-mode", default="application/json", help="Required output MIME type")
    parser.add_argument("--streaming", action="store_true", help="Require streaming capability")
    parser.add_argument("--max-latency-ms", type=int, default=500, help="Maximum SLA latency in ms")
    args = parser.parse_args(argv)

    try:
        raw_cards = json.loads(Path(args.cards_file).read_text(encoding="utf-8")) if args.cards_file else DEMO_CARDS
        cards = [parse_agent_card(c) for c in raw_cards]
        matcher = A2ACardMatcher(cards)
        report = matcher.rank(
            TaskRequirement(
                query=args.query,
                input_mode=args.input_mode,
                output_mode=args.output_mode,
                required_streaming=args.streaming,
                max_latency_ms=args.max_latency_ms,
            )
        )
        print(
            json.dumps(
                {
                    "status": "ok",
                    "matches": [
                        {
                            "agent_name": m.agent_name,
                            "matched_skill_id": m.matched_skill_id,
                            "score": m.score,
                            "sla_latency_ms": m.sla_latency_ms,
                        }
                        for m in report.matches
                    ],
                    "rejected": [
                        {"agent_name": r.agent_name, "reasons": list(r.reasons)} for r in report.rejected
                    ],
                },
                indent=2,
            )
        )
        return 0
    except (A2ACardError, json.JSONDecodeError, OSError) as exc:
        msg = exc.message if isinstance(exc, A2ACardError) else str(exc)
        print(json.dumps({"status": "error", "message": msg}, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
