"""CLI entrypoint for kv-cache-static-prefix-packer."""
import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .core import CacheBlock, PrefixPackError, compare_prefix_stability, pack_static_prefix


def _demo_payload() -> Dict[str, Any]:
    return {
        "blocks": [
            {"block_id": "user_msg", "role": "user", "content": "Review auth.py", "stability": "ephemeral"},
            {"block_id": "sys_prompt", "role": "system", "content": "You are a security engineer. request_id=req_abc99812", "stability": "immutable"},
            {"block_id": "core_tools", "role": "tools", "content": {"read_file": {"type": "object"}, "grep": {"type": "object"}}, "stability": "immutable"},
            {"block_id": "repo_map", "role": "context", "content": "Repo summary for service-api", "stability": "session"},
        ]
    }


def _pack_from_dict(payload: Dict[str, Any]) -> Dict[str, Any]:
    raw_blocks = payload.get("blocks", [])
    if not isinstance(raw_blocks, list) or not raw_blocks:
        raise PrefixPackError("Payload must include non-empty 'blocks' list.")
    blocks = [CacheBlock(**item) for item in raw_blocks]
    packed = pack_static_prefix(blocks)
    result = packed.to_dict()
    if "compare_blocks" in payload:
        blocks_b = [CacheBlock(**item) for item in payload["compare_blocks"]]
        packed_b = pack_static_prefix(blocks_b)
        result["comparison"] = compare_prefix_stability(packed, packed_b).to_dict()
    return result


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="kv-cache-static-prefix-packer", description="Pack prompt blocks for KV-cache stability.")
    parser.add_argument("--demo", action="store_true", help="Run built-in prefix packing and leak demo")
    parser.add_argument("--input", type=str, help="Path to JSON blocks payload")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args(argv)

    try:
        if args.demo:
            out = _pack_from_dict(_demo_payload())
        elif args.input:
            payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
            out = _pack_from_dict(payload)
        else:
            parser.error("Provide --input <path> or --demo")
            return 2
    except (OSError, json.JSONDecodeError, TypeError, PrefixPackError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2

    if args.json or args.demo:
        print(json.dumps(out, indent=2))
    else:
        print(f"prefix_hash={out['prefix_hash'][:12]} cacheable={out['cacheable_ratio']:.1%} leaks={len(out['leaks'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
