"""KV-Cache Static Prefix Packer and Volatility Leak Detector."""
from .core import (
    CacheBlock,
    PackedPrefix,
    PrefixComparison,
    PrefixLeak,
    PrefixPackError,
    canonicalize_content,
    compare_prefix_stability,
    pack_static_prefix,
    scan_prefix_leaks,
)

__version__ = "0.1.0"
__all__ = [
    "CacheBlock",
    "PackedPrefix",
    "PrefixComparison",
    "PrefixLeak",
    "PrefixPackError",
    "canonicalize_content",
    "compare_prefix_stability",
    "pack_static_prefix",
    "scan_prefix_leaks",
]
