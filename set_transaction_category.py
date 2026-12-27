#!/usr/bin/env python3
"""
Set the category of specific transactions in a HomeBank file, without a rule.

For one-off transactions whose memo is unique (e-transfers with reference
numbers, bill payments) so an auto-assignment rule would never match again.

Only uncategorized transactions are changed unless --include-categorized is given.
Internal transfers between your own accounts are never changed.

Examples:
  python3 set_transaction_category.py --contains "INTERAC ETRNSFR" --category "Hobbies/Leisure > Sports Leagues" --dry-run
  python3 set_transaction_category.py --contains "[IB]" --contains "2825 EGLINTON" --category 56
  python3 set_transaction_category.py --contains "INTERAC" --date 2025-07-09 --category 113
"""

from __future__ import annotations

import argparse
import datetime as dt
import shutil
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from category_rules_data import load_financial_record_categories
from homebank_xhb_io import write_homebank_v15

ROOT = Path(__file__).resolve().parent
DEFAULT_MASTER = ROOT / "FinancialRecord.xhb"


def resolve_category(value: str, cats: dict[int, str]) -> int:
    """Accept a category key ("113") or full path ("Hobbies/Leisure > Sports Leagues")."""
    if value.isdigit():
        key = int(value)
        if key not in cats:
            raise SystemExit(f"error: no category with key {key}")
        return key
    matches = [k for k, path in cats.items() if path.casefold() == value.casefold()]
    if not matches:
        raise SystemExit(f"error: no category with path {value!r} (use 'Parent > Child')")
    return matches[0]


def main() -> int:
    parser = argparse.ArgumentParser(description="Set the category on matching transactions")
    parser.add_argument("--master", type=Path, default=DEFAULT_MASTER)
    parser.add_argument(
        "--contains",
        action="append",
        required=True,
        help="Memo must contain this text (case-insensitive). Repeat to require several.",
    )
    parser.add_argument("--date", help="Only transactions on this date (YYYY-MM-DD)")
    parser.add_argument("--category", required=True, help="Category key or 'Parent > Child' path")
    parser.add_argument(
        "--include-categorized",
        action="store_true",
        help="Also overwrite transactions that already have a category",
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if not args.master.is_file():
        print(f"error: not found: {args.master}", file=sys.stderr)
        return 1

    cats = load_financial_record_categories(args.master)
    cat_key = resolve_category(args.category, cats)
    date_filter = dt.date.fromisoformat(args.date).toordinal() if args.date else None
    needles = [c.upper() for c in args.contains]

    root = ET.parse(args.master).getroot()
    changed = 0
    for ope in root.iter("ope"):
        memo = ope.attrib.get("wording") or ""
        if not all(n in memo.upper() for n in needles):
            continue
        if date_filter is not None and int(ope.attrib["date"]) != date_filter:
            continue
        if ope.attrib.get("dst_account") or ope.attrib.get("kxfer"):
            continue
        current = ope.attrib.get("category", "0")
        if current != "0" and not args.include_categorized:
            continue
        day = dt.date.fromordinal(int(ope.attrib["date"]))
        verb = "would set" if args.dry_run else "set"
        print(f"  {verb} {day} {float(ope.attrib['amount']):>10.2f}  {memo[:50]!r} -> {cats[cat_key]}")
        ope.attrib["category"] = str(cat_key)
        changed += 1

    print(f"{changed} transaction(s) {'would change' if args.dry_run else 'changed'}")
    if args.dry_run or not changed:
        return 0

    backup = args.master.with_suffix(args.master.suffix + ".pre-categorize.bak")
    shutil.copy2(args.master, backup)
    errors = write_homebank_v15(args.master, root)
    if errors:
        print("error: file would not be valid; nothing written:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1
    print(f"Backup: {backup}")
    print(f"Wrote: {args.master}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
