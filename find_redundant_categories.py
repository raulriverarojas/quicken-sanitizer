#!/usr/bin/env python3
"""
Find HomeBank categories with no transactions (and no used descendants).

Loads all <cat> elements (key, parent, name), then scans <ope> transactions.
For each transaction category, marks that category and every ancestor as used.
Categories never marked are redundant and safe to remove (unless you also need
them for auto-assignment rules — see --include-assignments).
"""

from __future__ import annotations

import argparse
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Category:
    key: int
    parent: int
    name: str


def parse_categories(root: ET.Element) -> dict[int, Category]:
    """Build category map from <cat key="..." parent="..." name="..."/>."""
    categories: dict[int, Category] = {}
    for elem in root.iter("cat"):
        key = int(elem.attrib["key"])
        parent = int(elem.attrib.get("parent", "0"))
        name = elem.attrib.get("name", "")
        categories[key] = Category(key=key, parent=parent, name=name)
    return categories


def category_refs_in_element(elem: ET.Element) -> list[int]:
    """Extract non-zero category keys from an element's attributes."""
    refs: list[int] = []
    raw = elem.attrib.get("category")
    if raw is not None:
        cat_id = int(raw)
        if cat_id != 0:
            refs.append(cat_id)
    return refs


def mark_used(
    cat_id: int,
    categories: dict[int, Category],
    used: set[int],
) -> None:
    """Mark category and all ancestors as used."""
    while cat_id != 0:
        if cat_id in used:
            return
        used.add(cat_id)
        cat = categories.get(cat_id)
        if cat is None:
            return
        cat_id = cat.parent


def find_redundant(
    categories: dict[int, Category],
    used: set[int],
) -> list[Category]:
    """Return categories not in used, sorted by key."""
    redundant = [c for k, c in sorted(categories.items()) if k not in used]
    return redundant


def collect_used_from_transactions(
    root: ET.Element,
    categories: dict[int, Category],
) -> set[int]:
    used: set[int] = set()
    for ope in root.iter("ope"):
        for cat_id in category_refs_in_element(ope):
            mark_used(cat_id, categories, used)
    return used


def collect_used_from_assignments(
    root: ET.Element,
    categories: dict[int, Category],
    used: set[int],
) -> None:
    for asg in root.iter("asg"):
        for cat_id in category_refs_in_element(asg):
            mark_used(cat_id, categories, used)


def purge_categories(root: ET.Element, redundant_keys: set[int]) -> int:
    """Remove <cat> elements whose key is redundant. Returns count removed."""
    removed = 0
    for parent in root.iter():
        to_remove = [
            child
            for child in list(parent)
            if child.tag == "cat" and int(child.attrib["key"]) in redundant_keys
        ]
        for child in to_remove:
            parent.remove(child)
            removed += 1
    return removed


def format_category(cat: Category, categories: dict[int, Category]) -> str:
    if cat.parent == 0 or cat.parent not in categories:
        return f'{cat.key}: {cat.name}'
    parent_name = categories[cat.parent].name
    return f'{cat.key}: {cat.name} (parent: {cat.parent} {parent_name})'


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Find HomeBank categories unused by transactions.",
    )
    parser.add_argument(
        "xhb",
        nargs="?",
        default="FinancialRecord.xhb",
        help="Path to HomeBank .xhb file (default: FinancialRecord.xhb)",
    )
    parser.add_argument(
        "--include-assignments",
        action="store_true",
        help="Also treat <asg> auto-assignment rules as category usage",
    )
    parser.add_argument(
        "--purge",
        metavar="OUTPUT",
        help="Write a copy with redundant <cat> elements removed",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Only print redundant category lines (or nothing)",
    )
    args = parser.parse_args()

    path = Path(args.xhb)
    if not path.is_file():
        print(f"error: file not found: {path}", file=sys.stderr)
        return 1

    tree = ET.parse(path)
    root = tree.getroot()
    categories = parse_categories(root)

    if not categories:
        print("error: no <cat> elements found", file=sys.stderr)
        return 1

    used = collect_used_from_transactions(root, categories)
    transaction_only_used = set(used)

    if args.include_assignments:
        collect_used_from_assignments(root, categories, used)

    redundant = find_redundant(categories, used)
    ope_count = sum(1 for _ in root.iter("ope"))

    if not args.quiet:
        print(f"File: {path}")
        print(f"Categories: {len(categories)}")
        print(f"Transactions (<ope>): {ope_count}")
        print(f"Used (from transactions): {len(transaction_only_used)}")
        if args.include_assignments:
            print(f"Used (after assignments): {len(used)}")
        print(f"Redundant: {len(redundant)}")
        print()

    if redundant:
        if not args.quiet:
            print("Redundant categories:")
        for cat in redundant:
            print(format_category(cat, categories))
    elif not args.quiet:
        print("No redundant categories.")

    if args.purge:
        redundant_keys = {c.key for c in redundant}
        removed = purge_categories(root, redundant_keys)
        out_path = Path(args.purge)
        tree.write(out_path, encoding="UTF-8", xml_declaration=True)
        if not args.quiet:
            print()
            print(f"Wrote {out_path} (removed {removed} <cat> elements)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
