"""Core A2A Agent Card validator and multi-criteria delegation candidate ranker."""
import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple
from urllib.parse import urlparse


MIME_RE = re.compile(r"^[a-zA-Z0-9.+-]+/[a-zA-Z0-9.+*-]+$")
TOKEN_RE = re.compile(r"[a-z0-9]+")


class A2ACardError(Exception):
    """Raised when an A2A /.well-known/agent.json card violates schema invariants."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class AgentSkill:
    """Single skill advertised on an A2A Agent Card."""

    id: str
    name: str
    description: str
    tags: Tuple[str, ...]
    input_modes: Tuple[str, ...]
    output_modes: Tuple[str, ...]


@dataclass(frozen=True)
class AgentCard:
    """Validated A2A Agent Card model."""

    name: str
    url: str
    version: str
    streaming: bool
    push_notifications: bool
    state_transition_history: bool
    default_input_modes: Tuple[str, ...]
    default_output_modes: Tuple[str, ...]
    security_schemes: Dict[str, Dict[str, Any]]
    security: Tuple[Dict[str, Tuple[str, ...]], ...]
    skills: Tuple[AgentSkill, ...]
    sla_latency_ms: int


@dataclass(frozen=True)
class TaskRequirement:
    """Delegation target requirements for ranking A2A agents."""

    query: str
    required_tags: Tuple[str, ...] = ()
    input_mode: Optional[str] = None
    output_mode: Optional[str] = None
    required_streaming: bool = False
    required_push_notifications: bool = False
    allowed_auth_types: Tuple[str, ...] = ()
    max_latency_ms: Optional[int] = None


@dataclass(frozen=True)
class MatchCandidate:
    """Eligible ranked A2A agent candidate."""

    agent_name: str
    url: str
    matched_skill_id: str
    score: float
    skill_score: float
    latency_score: float
    sla_latency_ms: int


@dataclass(frozen=True)
class RejectedCandidate:
    """Disqualified A2A agent with explicit reason."""

    agent_name: str
    reasons: Tuple[str, ...]


@dataclass(frozen=True)
class MatchReport:
    """Ranked matches plus disqualified agent diagnostics."""

    matches: Tuple[MatchCandidate, ...]
    rejected: Tuple[RejectedCandidate, ...]


def _validate_modes(modes: Any, field_name: str) -> Tuple[str, ...]:
    if not isinstance(modes, list) or not modes:
        raise A2ACardError("invalid_modes", f"'{field_name}' must be a non-empty list of MIME types.")
    cleaned: List[str] = []
    for m in modes:
        if not isinstance(m, str) or not MIME_RE.match(m.strip()):
            raise A2ACardError("invalid_mime", f"Invalid MIME type '{m}' in '{field_name}'.")
        cleaned.append(m.strip().lower())
    return tuple(cleaned)


def parse_agent_card(raw: Dict[str, Any]) -> AgentCard:
    """Parse and validate an A2A Agent Card dictionary."""
    if not isinstance(raw, dict):
        raise A2ACardError("invalid_card", "Agent card must be a JSON object.")

    name = str(raw.get("name", "")).strip()
    url = str(raw.get("url", "")).strip()
    version = str(raw.get("version", "")).strip()
    if not name or not version:
        raise A2ACardError("missing_identity", "Agent card requires non-empty 'name' and 'version'.")

    parsed_url = urlparse(url)
    host = (parsed_url.hostname or "").lower()
    scheme = parsed_url.scheme.lower()
    if not host or (scheme != "https" and not (scheme == "http" and host in ("localhost", "127.0.0.1", "::1"))):
        raise A2ACardError("insecure_url", f"Agent card URL '{url}' must be HTTPS or loopback HTTP.")

    caps = raw.get("capabilities") or {}
    if not isinstance(caps, dict):
        raise A2ACardError("invalid_capabilities", "'capabilities' must be an object.")

    default_in = _validate_modes(raw.get("defaultInputModes", ["text/plain"]), "defaultInputModes")
    default_out = _validate_modes(raw.get("defaultOutputModes", ["text/plain"]), "defaultOutputModes")

    schemes_raw = raw.get("securitySchemes") or {}
    if not isinstance(schemes_raw, dict):
        raise A2ACardError("invalid_security_schemes", "'securitySchemes' must be an object.")
    sec_reqs_raw = raw.get("security") or []
    sec_reqs: List[Dict[str, Tuple[str, ...]]] = []
    for item in sec_reqs_raw:
        if not isinstance(item, dict):
            raise A2ACardError("invalid_security", "Each entry in 'security' must be an object.")
        normalized_item: Dict[str, Tuple[str, ...]] = {}
        for scheme_key, scopes in item.items():
            if scheme_key not in schemes_raw:
                raise A2ACardError("undefined_security_scheme", f"Security requirement '{scheme_key}' not defined in securitySchemes.")
            normalized_item[scheme_key] = tuple(str(s) for s in (scopes or []))
        sec_reqs.append(normalized_item)

    skills_raw = raw.get("skills")
    if not isinstance(skills_raw, list) or not skills_raw:
        raise A2ACardError("missing_skills", "Agent card must define at least one skill.")
    skills: List[AgentSkill] = []
    for sk in skills_raw:
        if not isinstance(sk, dict) or not str(sk.get("id", "")).strip() or not str(sk.get("name", "")).strip():
            raise A2ACardError("invalid_skill", "Each skill requires non-empty 'id' and 'name'.")
        sk_in = _validate_modes(sk["inputModes"], "skill.inputModes") if "inputModes" in sk else default_in
        sk_out = _validate_modes(sk["outputModes"], "skill.outputModes") if "outputModes" in sk else default_out
        tags = tuple(str(t).strip().lower() for t in (sk.get("tags") or []) if str(t).strip())
        skills.append(
            AgentSkill(
                id=str(sk["id"]).strip(),
                name=str(sk["name"]).strip(),
                description=str(sk.get("description", "")).strip(),
                tags=tags,
                input_modes=sk_in,
                output_modes=sk_out,
            )
        )

    sla_ms = int(raw.get("slaLatencyMs", 500))
    if sla_ms <= 0:
        raise A2ACardError("invalid_sla", "slaLatencyMs must be positive.")

    return AgentCard(
        name=name,
        url=url,
        version=version,
        streaming=bool(caps.get("streaming", False)),
        push_notifications=bool(caps.get("pushNotifications", False)),
        state_transition_history=bool(caps.get("stateTransitionHistory", False)),
        default_input_modes=default_in,
        default_output_modes=default_out,
        security_schemes=schemes_raw,
        security=tuple(sec_reqs),
        skills=tuple(skills),
        sla_latency_ms=sla_ms,
    )


def _tokenize(text: str) -> Set[str]:
    return set(TOKEN_RE.findall((text or "").lower()))


class A2ACardMatcher:
    """Ranks A2A Agent Cards by capability, MIME modes, auth compatibility, skill fit, and SLA."""

    def __init__(self, cards: Iterable[AgentCard]) -> None:
        self.cards: Tuple[AgentCard, ...] = tuple(cards)

    def rank(self, req: TaskRequirement) -> MatchReport:
        query_tokens = _tokenize(req.query) | {t.lower() for t in req.required_tags}
        req_in = req.input_mode.lower() if req.input_mode else None
        req_out = req.output_mode.lower() if req.output_mode else None

        matches: List[MatchCandidate] = []
        rejected: List[RejectedCandidate] = []

        for card in self.cards:
            reasons: List[str] = []
            if req.required_streaming and not card.streaming:
                reasons.append("streaming_unsupported")
            if req.required_push_notifications and not card.push_notifications:
                reasons.append("push_notifications_unsupported")
            if req.max_latency_ms is not None and card.sla_latency_ms > req.max_latency_ms:
                reasons.append("sla_latency_exceeded")
            if req.allowed_auth_types:
                card_types = {str(v.get("type", "")).lower() for v in card.security_schemes.values() if isinstance(v, dict)}
                wanted = {t.lower() for t in req.allowed_auth_types}
                if card_types and not (card_types & wanted):
                    reasons.append("auth_scheme_incompatible")

            if reasons:
                rejected.append(RejectedCandidate(agent_name=card.name, reasons=tuple(reasons)))
                continue

            best_skill: Optional[AgentSkill] = None
            best_skill_score = -1.0
            mode_ok = False
            for sk in card.skills:
                if req_in and req_in not in sk.input_modes:
                    continue
                if req_out and req_out not in sk.output_modes:
                    continue
                mode_ok = True
                skill_tokens = set(sk.tags) | _tokenize(sk.name) | _tokenize(sk.description) | _tokenize(sk.id)
                if query_tokens:
                    overlap = len(query_tokens & skill_tokens) / float(len(query_tokens))
                else:
                    overlap = 1.0
                if req.required_tags and not set(t.lower() for t in req.required_tags).issubset(set(sk.tags)):
                    overlap *= 0.5
                if overlap > best_skill_score:
                    best_skill_score = overlap
                    best_skill = sk

            if not mode_ok or best_skill is None:
                rejected.append(RejectedCandidate(agent_name=card.name, reasons=("mime_mode_unsupported",)))
                continue

            latency_cap = float(req.max_latency_ms) if req.max_latency_ms else 2000.0
            latency_score = max(0.0, 1.0 - (card.sla_latency_ms / latency_cap))
            combined = round((0.75 * best_skill_score) + (0.25 * latency_score), 4)
            matches.append(
                MatchCandidate(
                    agent_name=card.name,
                    url=card.url,
                    matched_skill_id=best_skill.id,
                    score=combined,
                    skill_score=round(best_skill_score, 4),
                    latency_score=round(latency_score, 4),
                    sla_latency_ms=card.sla_latency_ms,
                )
            )

        matches.sort(key=lambda c: (-c.score, c.sla_latency_ms, c.agent_name))
        return MatchReport(matches=tuple(matches), rejected=tuple(rejected))
