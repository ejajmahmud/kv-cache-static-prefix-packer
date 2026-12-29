"""Core KV-cache prefix stability packer and cache-buster leak detector."""
import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Sequence, Tuple, Union


STABILITY_ORDER: Dict[str, int] = {"immutable": 0, "session": 1, "ephemeral": 2}
ROLE_ORDER: Dict[str, int] = {"system": 0, "tools": 1, "developer": 2, "context": 3, "user": 4, "assistant": 5}

LEAK_PATTERNS: Tuple[Tuple[str, Any, str], ...] = (
    ("ISO_TIMESTAMP", re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?\b"), "ISO-8601 timestamp busts KV prefix across turns"),
    ("UUID", re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[1-5][0-9a-fA-F]{3}-[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}\b"), "UUID value changes per request/session"),
    ("TRACE_OR_REQ_ID", re.compile(r"\b(?:request_id|trace_id|run_id|nonce)\s*[:=]\s*[A-Za-z0-9_-]{6,}\b", re.IGNORECASE), "Volatile request/trace identifier inside cacheable prefix"),
    ("UNIX_EPOCH_MS", re.compile(r"\b1[6-9]\d{8}(?:\d{3})?\b"), "Unix epoch timestamp in static prefix"),
    ("CURRENT_DATE_PHRASE", re.compile(r"\b(?:current time|current timestamp|today's date)\s*(?:is|:)\s*[^\n,.;]+", re.IGNORECASE), "Dynamic clock phrase inside cacheable block"),
)


class PrefixPackError(ValueError):
    """Raised when cache blocks have invalid stability tiers or structure."""


@dataclass(frozen=True)
class CacheBlock:
    """Single prompt segment with stability tier and ordering priority."""

    block_id: str
    role: str
    content: Union[str, Dict[str, Any], List[Any]]
    stability: str = "immutable"
    priority: int = 100

    def __post_init__(self) -> None:
        if not self.block_id or not self.block_id.strip():
            raise PrefixPackError("block_id must be a non-empty string.")
        if self.stability not in STABILITY_ORDER:
            raise PrefixPackError(f"Invalid stability '{self.stability}'. Allowed: {sorted(STABILITY_ORDER)}")
        if self.role not in ROLE_ORDER:
            raise PrefixPackError(f"Invalid role '{self.role}'. Allowed: {sorted(ROLE_ORDER)}")


@dataclass(frozen=True)
class PrefixLeak:
    """Volatile token detected inside an immutable or session-scoped block."""

    block_id: str
    kind: str
    match: str
    position: int
    message: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "block_id": self.block_id,
            "kind": self.kind,
            "match": self.match,
            "position": self.position,
            "message": self.message,
        }


@dataclass(frozen=True)
class PackedBlock:
    """Normalized, serialized block inside a PackedPrefix."""

    block_id: str
    role: str
    stability: str
    canonical_text: str
    token_estimate: int
    cache_breakpoint: bool

    def to_dict(self) -> Dict[str, Any]:
        return {
            "block_id": self.block_id,
            "role": self.role,
            "stability": self.stability,
            "token_estimate": self.token_estimate,
            "cache_breakpoint": self.cache_breakpoint,
            "sha256": hashlib.sha256(self.canonical_text.encode("utf-8")).hexdigest(),
        }


@dataclass(frozen=True)
class PackedPrefix:
    """Ordered prompt layout optimized for LLM prefix KV caching."""

    blocks: Tuple[PackedBlock, ...]
    prefix_hash: str
    breakpoint_indices: Tuple[int, ...]
    leaks: Tuple[PrefixLeak, ...]
    cached_tokens: int
    total_tokens: int
    cacheable_ratio: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "blocks": [b.to_dict() for b in self.blocks],
            "prefix_hash": self.prefix_hash,
            "breakpoint_indices": list(self.breakpoint_indices),
            "leaks": [l.to_dict() for l in self.leaks],
            "cached_tokens": self.cached_tokens,
            "total_tokens": self.total_tokens,
            "cacheable_ratio": round(self.cacheable_ratio, 4),
        }


@dataclass(frozen=True)
class PrefixComparison:
    """Comparison of KV-cache prefix reuse between two packed turns."""

    common_blocks: int
    reused_tokens: int
    total_b_tokens: int
    hit_ratio: float
    divergence_block_id: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "common_blocks": self.common_blocks,
            "reused_tokens": self.reused_tokens,
            "total_b_tokens": self.total_b_tokens,
            "hit_ratio": round(self.hit_ratio, 4),
            "divergence_block_id": self.divergence_block_id,
        }


def canonicalize_content(content: Union[str, Dict[str, Any], List[Any]]) -> str:
    """Deterministically serialize strings, dicts, or lists for stable prefix hashing."""
    if isinstance(content, str):
        return content.replace("\r\n", "\n").strip()
    if isinstance(content, (dict, list)):
        return json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    raise PrefixPackError(f"Unsupported block content type: {type(content).__name__}")


def _estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4) if text else 0


def scan_prefix_leaks(block_id: str, text: str, stability: str) -> List[PrefixLeak]:
    """Scan non-ephemeral blocks for timestamps, UUIDs, and volatile identifiers."""
    if stability == "ephemeral":
        return []
    leaks: List[PrefixLeak] = []
    for kind, pattern, message in LEAK_PATTERNS:
        for m in pattern.finditer(text):
            leaks.append(
                PrefixLeak(
                    block_id=block_id,
                    kind=kind,
                    match=m.group(0),
                    position=m.start(),
                    message=message,
                )
            )
    return leaks


def pack_static_prefix(blocks: Sequence[CacheBlock]) -> PackedPrefix:
    """Order blocks by stability tier, insert cache breakpoints, and flag prefix leaks."""
    if not blocks:
        raise PrefixPackError("At least one CacheBlock is required.")

    sorted_blocks = sorted(
        blocks,
        key=lambda b: (STABILITY_ORDER[b.stability], ROLE_ORDER[b.role], b.priority, b.block_id),
    )

    last_immutable = max((i for i, b in enumerate(sorted_blocks) if b.stability == "immutable"), default=-1)
    last_session = max((i for i, b in enumerate(sorted_blocks) if b.stability == "session"), default=-1)
    breakpoints = {idx for idx in (last_immutable, last_session) if idx >= 0}

    packed: List[PackedBlock] = []
    leaks: List[PrefixLeak] = []
    hasher = hashlib.sha256()
    cached_tokens = 0
    total_tokens = 0

    for idx, blk in enumerate(sorted_blocks):
        text = canonicalize_content(blk.content)
        toks = _estimate_tokens(text)
        total_tokens += toks
        leaks.extend(scan_prefix_leaks(blk.block_id, text, blk.stability))
        if blk.stability in ("immutable", "session"):
            cached_tokens += toks
            hasher.update(f"{blk.role}:{blk.block_id}:{text}\n".encode("utf-8"))
        packed.append(
            PackedBlock(
                block_id=blk.block_id,
                role=blk.role,
                stability=blk.stability,
                canonical_text=text,
                token_estimate=toks,
                cache_breakpoint=(idx in breakpoints),
            )
        )

    ratio = (cached_tokens / total_tokens) if total_tokens > 0 else 0.0
    return PackedPrefix(
        blocks=tuple(packed),
        prefix_hash=hasher.hexdigest(),
        breakpoint_indices=tuple(sorted(breakpoints)),
        leaks=tuple(leaks),
        cached_tokens=cached_tokens,
        total_tokens=total_tokens,
        cacheable_ratio=ratio,
    )


def compare_prefix_stability(turn_a: PackedPrefix, turn_b: PackedPrefix) -> PrefixComparison:
    """Measure exact prefix KV-cache reuse between two packed prompt turns."""
    common = 0
    reused_tokens = 0
    divergence_id = ""
    limit = min(len(turn_a.blocks), len(turn_b.blocks))
    for i in range(limit):
        ba, bb = turn_a.blocks[i], turn_b.blocks[i]
        if ba.role == bb.role and ba.canonical_text == bb.canonical_text:
            common += 1
            reused_tokens += bb.token_estimate
        else:
            divergence_id = bb.block_id
            break
    if not divergence_id and len(turn_b.blocks) > common:
        divergence_id = turn_b.blocks[common].block_id

    hit_ratio = (reused_tokens / turn_b.total_tokens) if turn_b.total_tokens > 0 else 0.0
    return PrefixComparison(
        common_blocks=common,
        reused_tokens=reused_tokens,
        total_b_tokens=turn_b.total_tokens,
        hit_ratio=hit_ratio,
        divergence_block_id=divergence_id,
    )
