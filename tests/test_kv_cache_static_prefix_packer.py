import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from kv_cache_static_prefix_packer import (
    CacheBlock,
    PrefixPackError,
    compare_prefix_stability,
    pack_static_prefix,
)
from kv_cache_static_prefix_packer.cli import main


class TestKvCacheStaticPrefixPacker(unittest.TestCase):
    def test_orders_immutable_before_session_before_ephemeral(self):
        blocks = [
            CacheBlock("u1", "user", "Dynamic question", stability="ephemeral"),
            CacheBlock("c1", "context", "Session repo index", stability="session"),
            CacheBlock("t1", "tools", {"b": 2, "a": 1}, stability="immutable"),
            CacheBlock("s1", "system", "System instructions", stability="immutable"),
        ]
        packed = pack_static_prefix(blocks)
        self.assertEqual([b.block_id for b in packed.blocks], ["s1", "t1", "c1", "u1"])
        self.assertEqual(packed.breakpoint_indices, (1, 2))
        self.assertEqual(packed.blocks[1].canonical_text, '{"a":1,"b":2}')

    def test_detects_timestamp_uuid_and_request_id_leaks(self):
        blocks = [
            CacheBlock(
                "sys",
                "system",
                "Time: 2026-12-29T01:02:03Z id=550e8400-e29b-41d4-a716-446655440000 trace_id=tr_991122",
                stability="immutable",
            ),
            CacheBlock("usr", "user", "Today 2026-12-29T01:02:03Z", stability="ephemeral"),
        ]
        packed = pack_static_prefix(blocks)
        kinds = {leak.kind for leak in packed.leaks}
        self.assertEqual(kinds, {"ISO_TIMESTAMP", "UUID", "TRACE_OR_REQ_ID"})
        self.assertTrue(all(leak.block_id == "sys" for leak in packed.leaks))

    def test_canonical_tool_serialization_preserves_prefix_hash(self):
        a = pack_static_prefix([
            CacheBlock("tools", "tools", {"zeta": 1, "alpha": {"y": 2, "x": 1}}, stability="immutable"),
        ])
        b = pack_static_prefix([
            CacheBlock("tools", "tools", {"alpha": {"x": 1, "y": 2}, "zeta": 1}, stability="immutable"),
        ])
        self.assertEqual(a.prefix_hash, b.prefix_hash)

    def test_compare_prefix_stability_measures_reuse_and_divergence(self):
        t1 = pack_static_prefix([
            CacheBlock("sys", "system", "Base system prompt for coding agent", stability="immutable"),
            CacheBlock("usr", "user", "Turn 1 ask", stability="ephemeral"),
        ])
        t2 = pack_static_prefix([
            CacheBlock("sys", "system", "Base system prompt for coding agent", stability="immutable"),
            CacheBlock("usr", "user", "Turn 2 follow-up ask", stability="ephemeral"),
        ])
        cmp_res = compare_prefix_stability(t1, t2)
        self.assertEqual(cmp_res.common_blocks, 1)
        self.assertEqual(cmp_res.divergence_block_id, "usr")
        self.assertGreater(cmp_res.hit_ratio, 0.5)

    def test_invalid_blocks_raise_prefix_pack_error(self):
        with self.assertRaises(PrefixPackError):
            CacheBlock("", "system", "ok")
        with self.assertRaises(PrefixPackError):
            CacheBlock("s", "system", "ok", stability="permanent")
        with self.assertRaises(PrefixPackError):
            pack_static_prefix([])

    def test_cli_demo_and_input_file(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["--demo", "--json"])
        self.assertEqual(rc, 0)
        demo = json.loads(buf.getvalue())
        self.assertEqual(len(demo["leaks"]), 1)

        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "blocks.json"
            p.write_text(json.dumps({
                "blocks": [
                    {"block_id": "s", "role": "system", "content": "Hello", "stability": "immutable"},
                    {"block_id": "u", "role": "user", "content": "World", "stability": "ephemeral"},
                ]
            }), encoding="utf-8")
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = main(["--input", str(p), "--json"])
            self.assertEqual(rc2, 0)
            data2 = json.loads(buf2.getvalue())
            self.assertEqual(data2["leaks"], [])
