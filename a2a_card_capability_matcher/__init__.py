"""A2A Card Capability Matcher: /.well-known/agent.json parser, validator & delegation ranker."""
from .core import (
    A2ACardError,
    A2ACardMatcher,
    AgentCard,
    AgentSkill,
    MatchCandidate,
    MatchReport,
    RejectedCandidate,
    TaskRequirement,
    parse_agent_card,
)

__version__ = "0.1.0"
__all__ = [
    "A2ACardError",
    "A2ACardMatcher",
    "AgentCard",
    "AgentSkill",
    "MatchCandidate",
    "MatchReport",
    "RejectedCandidate",
    "TaskRequirement",
    "parse_agent_card",
]
