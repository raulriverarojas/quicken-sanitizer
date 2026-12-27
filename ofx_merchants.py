"""
Parse merchant names from transaction sources:

- Quicken / QuickBooks OFX exports (.qfx / .qbo): the <NAME> of each transaction.
- A HomeBank file (.xhb): the memo (wording) of each *uncategorized* transaction,
  so rules can be generated for transactions already in HomeBank.
"""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from pathlib import Path

SUPPORTED_FORMATS = ("qfx", "qbo", "xhb", "auto")


def detect_format(path: Path, fmt: str) -> str:
    if fmt != "auto":
        if fmt not in ("qfx", "qbo", "xhb"):
            raise ValueError(f"unsupported format: {fmt!r}")
        return fmt
    suffix = path.suffix.lower().lstrip(".")
    if suffix in ("qfx", "qbo", "xhb"):
        return suffix
    raise ValueError(
        f"cannot detect format from {path.name!r}; use --format qfx, qbo or xhb"
    )


def uncategorized_memos(path: Path) -> list[str]:
    """
    Memos of uncategorized transactions in a HomeBank file, in file order.
    Internal transfers (dst_account / kxfer) are skipped: they need no category.
    """
    root = ET.parse(path).getroot()
    memos: list[str] = []
    for ope in root.iter("ope"):
        if ope.attrib.get("category", "0") != "0":
            continue
        if ope.attrib.get("dst_account") or ope.attrib.get("kxfer"):
            continue
        memo = (ope.attrib.get("wording") or "").strip()
        if memo:
            memos.append(memo)
    return memos


def parse_merchant_names(path: Path, fmt: str = "auto") -> list[str]:
    """
    Return merchant strings from <NAME> tags in STMTTRN blocks, in file order.
    QFX and QBO use the same OFX SGML shape for card/bank exports in this project.
    """
    if detect_format(path, fmt) == "xhb":
        return uncategorized_memos(path)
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
