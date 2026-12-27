#!/usr/bin/env python3
"""
Generate temp-category-rules.xhb from an OFX export and align categories with FinancialRecord.xhb.

FinancialRecord.xhb is the source of truth. The temp file keeps payees and auto-assignment
rules only; category keys must reference FinancialRecord.

Examples:
  python3 align_temp_category_rules.py --source cibc-lifetime_redacted.qfx --format qfx
  python3 align_temp_category_rules.py --source bmo-quickbooks_redacted.qbo --format qbo
  python3 align_temp_category_rules.py --source cibc-lifetime_redacted.qfx  # format from extension
  python3 align_temp_category_rules.py --source FinancialRecord.xhb --skip-unmapped
      # rules for transactions already in HomeBank that have no category
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from category_rules_data import (
    generate_payees_and_rules,
    load_financial_record_categories,
    match_category,
)
from homebank_xhb_io import HOMEBANK_FILE_VERSION
from ofx_merchants import detect_format, unique_merchants

ROOT = Path(__file__).resolve().parent
DEFAULT_MASTER = ROOT / "FinancialRecord.xhb"
DEFAULT_OUTPUT = ROOT / "temp-category-rules.xhb"


def escape_xml_attr(s: str) -> str:
    return (
        s.replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
    )


def build_xhb(
    fr_cats: dict[int, str],
    payees: list[tuple[int, str]],
    rules: list[tuple[str, str, int, int]],
) -> str:
    lines = [
        '<?xml version="1.0"?>',
        f'<homebank v="{HOMEBANK_FILE_VERSION}">',
        "",
        "  <properties>",
        '    <prop key="account.base" name="Default currency">CAD</prop>',
        "  </properties>",
        "",
        "  <!-- Payees for import auto-assignment rules -->",
        "  <!-- Categories: defined only in FinancialRecord.xhb (source of truth) -->",
    ]

    for key, name in payees:
        esc = escape_xml_attr(name)
        lines.append(f'  <pay key="{key}" name="{esc}"/>')

    used_cats: dict[int, str] = {}
    lines.extend(["", "  <!-- Auto-assignment rules (field 1 = memo/wording) -->"])

    for i, (rname, searchtext, payee_key, cat_key) in enumerate(rules, 1):
        cat_path = fr_cats[cat_key]
        used_cats[cat_key] = cat_path
        esc_name = escape_xml_attr(rname)
        esc_search = escape_xml_attr(searchtext)
        lines.append(
            f'  <asg key="{i}" name="{esc_name}" exact="0" field="1" '
            f'searchtext="{esc_search}" payee="{payee_key}" category="{cat_key}"/>'
        )

    lines.extend(
        [
            "",
            "  <!-- FinancialRecord category keys used above:",
        ]
    )
    for key in sorted(used_cats):
        lines.append(f"       {key}: {used_cats[key]}")
    lines.extend(["  -->", "", "</homebank>", ""])

    return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate temp-category-rules.xhb from QFX/QBO and align with FinancialRecord.xhb",
    )
    parser.add_argument(
        "--source",
        type=Path,
        required=True,
        help="OFX export (.qfx / .qbo) or HomeBank file (.xhb)",
    )
    parser.add_argument(
        "--format",
        choices=("auto", "qfx", "qbo", "xhb"),
        default="auto",
        help="Source type (default: auto from file extension). xhb = memos of "
        "uncategorized transactions in a HomeBank file",
    )
    parser.add_argument(
        "--master",
        type=Path,
        default=DEFAULT_MASTER,
        help=f"FinancialRecord master XHB (default: {DEFAULT_MASTER.name})",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"Output temp rules file (default: {DEFAULT_OUTPUT.name})",
    )
    parser.add_argument(
        "--skip-unmapped",
        action="store_true",
        help="List merchants with no mapping but still write rules for the rest "
        "(default: stop so you can add mappings)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)

    if not args.master.is_file():
        raise SystemExit(f"Missing source of truth: {args.master}")
    if not args.source.is_file():
        raise SystemExit(f"Missing OFX source: {args.source}")

    fmt = detect_format(args.source.resolve(), args.format)
    merchants = unique_merchants(args.source, fmt)
    if not merchants:
        raise SystemExit(f"No <NAME> merchants found in {args.source}")

    fr_cats = load_financial_record_categories(args.master)

    unmapped: list[str] = []
    for merchant in merchants:
        try:
            match_category(merchant, fr_cats)
        except ValueError:
            unmapped.append(merchant)
    if unmapped:
        print("Unmapped merchants (add to SEARCHTEXT_TO_CATEGORY in category_rules_data.py):", file=sys.stderr)
        for m in unmapped:
            print(f"  {m!r}", file=sys.stderr)
        if not args.skip_unmapped:
            raise SystemExit(f"{len(unmapped)} merchant(s) have no category mapping")
        print(f"  --skip-unmapped: no rules for these {len(unmapped)}", file=sys.stderr)
        skipped = set(unmapped)
        merchants = [m for m in merchants if m not in skipped]
        if not merchants:
            raise SystemExit("No mapped merchants left; nothing to write")

    payees, rules = generate_payees_and_rules(merchants, fr_cats)
    content = build_xhb(fr_cats, payees, rules)
    args.output.write_text(content, encoding="utf-8")

    cat_keys = {cat_key for _, _, _, cat_key in rules}
    print(f"Wrote {args.output}")
    print(f"  Source: {args.source.name} ({fmt}, {len(merchants)} unique merchants)")
    print(f"  Payees: {len(payees)}")
    print(f"  Rules: {len(rules)}")
    print(f"  FinancialRecord categories referenced: {len(cat_keys)}")
    print("  No new <cat> elements (all keys from FinancialRecord.xhb)")


if __name__ == "__main__":
    main()
