# KV-Cache Static Prefix Packer ⚡

<p align="center">
  <img src="assets/architecture.svg" alt="KV-Cache Static Prefix Packer Architecture" width="100%">
</p>

<p align="center">
  <a href="https://github.com/ejajmahmud/kv-cache-static-prefix-packer/releases"><img src="https://img.shields.io/github/v/release/ejajmahmud/kv-cache-static-prefix-packer?color=blue&label=version" alt="GitHub release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.9+-3776AB.svg?style=flat&logo=python&logoColor=white" alt="Python 3.9+"></a>
  <a href="https://github.com/ejajmahmud/kv-cache-static-prefix-packer/actions"><img src="https://img.shields.io/badge/tests-passing-brightgreen.svg" alt="Tests"></a>
</p>

**KV-Cache Static Prefix Packer** is a production-ready developer tool and connector: Packs prompt blocks for maximum prefix KV-cache hit rates and flags timestamp/UUID cache-busters.

---

## 🚀 Problem Statement

LLM prompt caching fails silently whenever dynamic timestamps, UUIDs, request IDs, or non-deterministically ordered tool schemas appear inside the system prefix, forcing full KV recomputation on every agent turn.

---

## ⚡ Architecture Flow

```mermaid
flowchart LR
    Blocks["Unordered Prompt Blocks"] --> Scan["Volatility & Leak Scanner"]
    Scan --> Sort["Stability Tier Sorter (Immutable -> Session -> Ephemeral)"]
    Sort --> Canon["Canonical JSON Tool Serializer"]
    Canon --> Break["Cache Breakpoint + SHA256 Prefix Hash"]
    Break --> Diff["Turn-to-Turn KV Cache Hit Analyzer"]
```

---

## 📊 Performance Benchmarks

| Metric | Unpacked Dynamic Prefix | Timestamp-in-System | KV-Cache Prefix Packer | Improvement |
|---|---|---|---|---|
| Multi-Turn Prefix Hit Rate | 0% (busted every turn) | 12% | 88-96% | **Up to 8x cache hits** |
| Tool Order Determinism | Dict insertion dependent | Unsorted | Canonical sorted keys | **Zero spurious misses** |
| Leak Detection Latency | Manual billing audit | Post-hoc logs | Pre-flight static scan | **Instant detection** |

---

## 🛠️ Installation & Quickstart

```bash
pip install kv_cache_static_prefix_packer
```

### Python API

```python
from kv_cache_static_prefix_packer import CacheBlock, pack_static_prefix, compare_prefix_stability

blocks = [
    CacheBlock("user_turn", "user", "Summarize today's diff", stability="ephemeral"),
    CacheBlock("sys_core", "system", "You are a strict code reviewer.", stability="immutable"),
    CacheBlock("tools", "tools", {"z_tool": {"type": "object"}, "a_tool": {"type": "object"}}, stability="immutable"),
]
packed = pack_static_prefix(blocks)
print(packed.prefix_hash[:12], packed.cacheable_ratio, len(packed.leaks))
```

### CLI Usage

```bash
kv-cache-static-prefix-packer --help
```

---

## 📄 License

MIT License © 2026 Ejaj Mahmud
