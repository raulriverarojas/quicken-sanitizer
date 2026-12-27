"""Parse merchant names from Quicken OFX (QFX / QBO) export files."""

from __future__ import annotations

import html
import re
from pathlib import Path

SUPPORTED_FORMATS = ("qfx", "qbo", "auto")


def detect_format(path: Path, fmt: str) -> str:
    if fmt != "auto":
        if fmt not in ("qfx", "qbo"):
            raise ValueError(f"unsupported format: {fmt!r}")
        return fmt
    suffix = path.suffix.lower().lstrip(".")
    if suffix in ("qfx", "qbo"):
        return suffix
    raise ValueError(
        f"cannot detect format from {path.name!r}; use --format qfx or --format qbo"
    )


def parse_merchant_names(path: Path, fmt: str = "auto") -> list[str]:
    """
    Return merchant strings from <NAME> tags in STMTTRN blocks, in file order.
    QFX and QBO use the same OFX SGML shape for card/bank exports in this project.
    """
    detect_format(path, fmt)
    text = path.read_text(encoding="utf-8", errors="replace")
    names = re.findall(r"<NAME>([^<\r\n]+)", text, flags=re.IGNORECASE)
    # OFX escapes & as &amp; — decode so payees/patterns use the real characters.
    return [html.unescape(n).strip() for n in names if n.strip()]


def unique_merchants(path: Path, fmt: str = "auto") -> list[str]:
    """Unique merchant names, stable order (first occurrence)."""
    seen: set[str] = set()
    out: list[str] = []
    for name in parse_merchant_names(path, fmt):
        key = name.upper()
        if key not in seen:
            seen.add(key)
            out.append(name)
    return out
