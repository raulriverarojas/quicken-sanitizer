#!/usr/bin/env python3
"""Repair a .xhb file for HomeBank v1.5 compatibility."""

from __future__ import annotations

import argparse
import shutil
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from homebank_xhb_io import finalize_for_homebank_v15, validate_homebank_v15, write_homebank_v15


def fix(path: Path, dry_run: bool) -> int:
    tree = ET.parse(path)
    root = tree.getroot()
    fixed = finalize_for_homebank_v15(root)
    errors = validate_homebank_v15(root)

    print(f"File: {path}")
    print(f"Assignment rules normalized: {fixed}")
    print(f"Payees: {sum(1 for _ in root.iter('pay'))}")

    if errors:
        print("Validation errors:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    if dry_run:
        print("Dry run — validation passed, no file written.")
        return 0

    backup = path.with_suffix(path.suffix + ".pre-fix.bak")
    shutil.copy2(path, backup)
    write_errors = write_homebank_v15(path, root)
    if write_errors:
        print("Write failed:", write_errors, file=sys.stderr)
        return 1
    print(f"Backup: {backup}")
    print(f"Wrote: {path}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Repair HomeBank v1.5 xhb compatibility")
    parser.add_argument("xhb", type=Path, nargs="?", default=Path("FinancialRecord.xhb"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if not args.xhb.is_file():
        print(f"error: not found: {args.xhb}", file=sys.stderr)
        return 1
    return fix(args.xhb, args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
