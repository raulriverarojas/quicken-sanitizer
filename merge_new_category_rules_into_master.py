#!/usr/bin/env python3
"""
Merge payees, categories, and auto-assignment rules from temp-category-rules.xhb
into FinancialRecord.xhb (master).

Always writes a HomeBank v1.5-valid file:
  - <asg> uses flags + name=pattern (not searchtext/field)
  - Section order: … categories → assignments → payees → transactions
  - Validated before write; refuses to save if checks fail

Usage:
  python3 merge_new_category_rules_into_master.py
  python3 merge_new_category_rules_into_master.py --dry-run
  python3 merge_new_category_rules_into_master.py --repair
"""

from __future__ import annotations

import argparse
import html
import shutil
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from homebank_xhb_io import (
    finalize_for_homebank_v15,
    validate_homebank_v15,
    write_homebank_v15,
)

ROOT = Path(__file__).resolve().parent
DEFAULT_MASTER = ROOT / "FinancialRecord.xhb"
DEFAULT_TEMP = ROOT / "temp-category-rules.xhb"


def unescape_name(name: str) -> str:
    return html.unescape(name)


def normalize_name(name: str) -> str:
    return unescape_name(name).casefold().strip()


def max_key(root: ET.Element, tag: str) -> int:
    keys = [int(e.attrib["key"]) for e in root.iter(tag) if "key" in e.attrib]
    return max(keys) if keys else 0


def category_path(key: int, cats: dict[int, tuple[str, int]]) -> str:
    parts: list[str] = []
    seen: set[int] = set()
    k = key
    while k and k not in seen:
        seen.add(k)
        if k not in cats:
            break
        name, parent = cats[k]
        parts.append(unescape_name(name))
        k = parent
    return " > ".join(reversed(parts))


def load_categories(root: ET.Element) -> dict[int, tuple[str, int]]:
    cats: dict[int, tuple[str, int]] = {}
    for elem in root.iter("cat"):
        key = int(elem.attrib["key"])
        name = elem.attrib.get("name", "")
        parent = int(elem.attrib.get("parent", "0"))
        cats[key] = (name, parent)
    return cats


def build_path_index(cats: dict[int, tuple[str, int]]) -> dict[str, int]:
    return {category_path(k, cats).casefold(): k for k in cats}


def rule_pattern(elem: ET.Element) -> str:
    if "searchtext" in elem.attrib:
        return unescape_name(elem.attrib["searchtext"])
    return unescape_name(elem.attrib.get("name", ""))


def rule_label(elem: ET.Element) -> str:
    return unescape_name(elem.attrib.get("name", rule_pattern(elem)))


def rule_category(elem: ET.Element) -> int | None:
    raw = elem.attrib.get("category")
    return int(raw) if raw else None


def collect_existing_patterns(master_root: ET.Element) -> list[tuple[str, int | None]]:
    """Existing master rules as (UPPERCASE pattern, category key)."""
    patterns: list[tuple[str, int | None]] = []
    for asg in master_root.iter("asg"):
        pat = rule_pattern(asg).upper().strip()
        if pat:
            patterns.append((pat, rule_category(asg)))
    return patterns


def is_duplicate_rule(
    pattern: str,
    category: int | None,
    existing: list[tuple[str, int | None]],
) -> tuple[bool, str | None, int | None]:
    """
    Return (is_duplicate, reason, conflicting_category).

    A new rule is redundant when an existing rule's pattern is a substring of the
    new pattern: every memo the new rule would match is already matched by the
    existing (broader or equal) rule, which sits earlier in the rule order.
    The reverse case (new rule is broader than an existing one) is NOT a
    duplicate: the new rule catches memos the existing rule misses.

    conflicting_category is set when the covering rule assigns a different
    category, i.e. skipping silently would lose the categorization you wanted.
    """
    upper = pattern.upper().strip()
    if not upper:
        return True, "empty pattern", None
    for ex, ex_cat in existing:
        if upper == ex:
            reason = f"exact match with existing rule {ex!r}"
        elif ex in upper:
            reason = f"already covered by broader existing rule {ex!r}"
        else:
            continue
        conflict = ex_cat if (ex_cat is not None and ex_cat != category) else None
        return True, reason, conflict
    return False, None, None


def temp_asg_to_master_elem(
    temp_asg: ET.Element,
    new_key: int,
    pos: int,
    payee_key: int | None,
    category_key: int | None,
) -> ET.Element:
    """
    Build v1.5-compatible <asg>: flags + name=pattern (memo substring match).
    HomeBank v1.5 does not accept searchtext/field attributes on disk.
    """
    pattern = rule_pattern(temp_asg)
    flags = "260" if temp_asg.attrib.get("patt") == "1" else "14"

    attrs: dict[str, str] = {
        "key": str(new_key),
        "flags": flags,
        "pos": str(pos),
        "name": pattern,
        "amount": "0",
    }
    if category_key is not None:
        attrs["category"] = str(category_key)
    if payee_key is not None:
        attrs["payee"] = str(payee_key)

    return ET.Element("asg", attrs)


def write_master(path: Path, root: ET.Element, backup: bool) -> int:
    """Finalize, validate, and write. Returns exit code."""
    fixed = finalize_for_homebank_v15(root)
    errors = validate_homebank_v15(root)
    if errors:
        print("error: file would not be valid for HomeBank v1.5:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1
    if backup:
        bak = path.with_suffix(path.suffix + ".bak")
        shutil.copy2(path, bak)
        print(f"Backup: {bak}")
    write_homebank_v15(path, root)
    print(f"Wrote: {path} (validated HomeBank v1.5, {fixed} rule(s) normalized)")
    return 0


def find_insert_index(root: ET.Element, before_tag: str) -> int:
    for i, child in enumerate(root):
        if child.tag == before_tag:
            return i
    return len(list(root))


def merge(
    master_path: Path,
    temp_path: Path,
    output_path: Path | None,
    dry_run: bool,
    repair_only: bool,
    verbose: bool,
) -> int:
    if not master_path.is_file():
        print(f"error: master not found: {master_path}", file=sys.stderr)
        return 1
    if not temp_path.is_file():
        print(f"error: temp not found: {temp_path}", file=sys.stderr)
        return 1

    master_tree = ET.parse(master_path)
    temp_tree = ET.parse(temp_path)
    master_root = master_tree.getroot()
    temp_root = temp_tree.getroot()

    master_cats = load_categories(master_root)
    path_index = build_path_index(master_cats)

    # Build payee map (existing + temp names)
    master_pay_by_name: dict[str, int] = {}
    for pay in master_root.iter("pay"):
        master_pay_by_name[normalize_name(pay.attrib["name"])] = int(pay.attrib["key"])

    temp_pay_key_to_master: dict[int, int] = {}
    for pay in temp_root.iter("pay"):
        tkey = int(pay.attrib["key"])
        norm = normalize_name(pay.attrib["name"])
        if norm in master_pay_by_name:
            temp_pay_key_to_master[tkey] = master_pay_by_name[norm]

    if repair_only:
        if dry_run:
            finalize_for_homebank_v15(master_root)
            errors = validate_homebank_v15(master_root)
            if errors:
                for e in errors:
                    print(f"  - {e}")
                return 1
            print("Validation passed — file can be repaired.")
            return 0
        out = output_path or master_path
        return write_master(out, master_root, backup=(out == master_path))

    next_cat_key = max_key(master_root, "cat") + 1
    next_pay_key = max_key(master_root, "pay") + 1
    next_asg_key = max_key(master_root, "asg") + 1
    next_pos = max((int(a.attrib.get("pos", "0")) for a in master_root.iter("asg")), default=0) + 1

    # Payees are added lazily: only when a rule that references them is added,
    # so rules skipped as duplicates don't leave orphan payees behind.
    temp_pay_by_key = {int(p.attrib["key"]): p.attrib["name"] for p in temp_root.iter("pay")}
    payees_added = 0

    def ensure_payee(tkey: int) -> int | None:
        """Return the master key for temp payee tkey, adding it if needed."""
        nonlocal next_pay_key, payees_added
        if tkey in temp_pay_key_to_master:
            return temp_pay_key_to_master[tkey]
        name = temp_pay_by_key.get(tkey)
        if name is None:
            return None
        norm = normalize_name(name)
        if norm in master_pay_by_name:
            temp_pay_key_to_master[tkey] = master_pay_by_name[norm]
            return temp_pay_key_to_master[tkey]
        key = next_pay_key
        next_pay_key += 1
        payees_added += 1
        master_pay_by_name[norm] = key
        temp_pay_key_to_master[tkey] = key
        if dry_run:
            print(f"  [pay] would add: {unescape_name(name)}")
        else:
            elem = ET.Element("pay", {"key": str(key), "name": name})
            master_root.insert(find_insert_index(master_root, "ope"), elem)
            print(f"  [pay] added key={key}: {unescape_name(name)}")
        return key

    temp_cats = load_categories(temp_root)
    temp_cat_key_to_master: dict[int, int] = {}
    for key in temp_cats:
        path = category_path(key, temp_cats).casefold()
        if path in path_index:
            temp_cat_key_to_master[key] = path_index[path]

    def depth(k: int) -> int:
        d = 0
        p = temp_cats[k][1]
        while p:
            d += 1
            p = temp_cats.get(p, ("", 0))[1]
        return d

    for tkey in sorted(temp_cats, key=depth):
        if tkey in temp_cat_key_to_master:
            continue
        name, parent = temp_cats[tkey]
        path = category_path(tkey, temp_cats)
        if path.casefold() in path_index:
            temp_cat_key_to_master[tkey] = path_index[path.casefold()]
            continue
        master_parent = "0"
        if parent:
            if parent not in temp_cat_key_to_master:
                print(f"  warning: skip category {path!r}", file=sys.stderr)
                continue
            master_parent = str(temp_cat_key_to_master[parent])
        if dry_run:
            print(f"  [cat] would add: {path}")
            temp_cat_key_to_master[tkey] = next_cat_key
            path_index[path.casefold()] = next_cat_key
            next_cat_key += 1
            continue
        attrs: dict[str, str] = {"key": str(next_cat_key), "name": name, "flags": "0"}
        if master_parent != "0":
            attrs["parent"] = master_parent
        master_root.insert(find_insert_index(master_root, "asg"), ET.Element("cat", attrs))
        temp_cat_key_to_master[tkey] = next_cat_key
        next_cat_key += 1

    master_cats = load_categories(master_root)
    master_cat_keys = set(master_cats)
    existing_patterns = collect_existing_patterns(master_root)
    rules_added = 0
    rules_skipped = 0

    temp_pay_names = {
        int(p.attrib["key"]): unescape_name(p.attrib["name"]) for p in temp_root.iter("pay")
    }

    def describe_category(temp_key: int, master_key: int) -> str:
        if temp_key in temp_cats:
            return category_path(temp_key, temp_cats)
        return category_path(master_key, master_cats) or f"key {master_key}"

    for temp_asg in temp_root.iter("asg"):
        pattern = rule_pattern(temp_asg)
        label = rule_label(temp_asg)

        cat_raw = temp_asg.attrib.get("category")
        if not cat_raw:
            rules_skipped += 1
            if verbose:
                print(f"  [skip] {label}: no category")
            continue
        temp_cat = int(cat_raw)
        if temp_cat in temp_cat_key_to_master:
            master_cat = temp_cat_key_to_master[temp_cat]
        elif temp_cat in master_cat_keys:
            master_cat = temp_cat
        else:
            print(f"  warning: skip {pattern!r} — unknown category {temp_cat}", file=sys.stderr)
            rules_skipped += 1
            continue

        dup, reason, conflict_cat = is_duplicate_rule(pattern, master_cat, existing_patterns)
        if dup:
            rules_skipped += 1
            if conflict_cat is not None:
                print(
                    f"  warning: skip {pattern!r} ({describe_category(temp_cat, master_cat)}) — "
                    f"{reason}, which assigns {category_path(conflict_cat, master_cats) or conflict_cat!r} instead. "
                    "Add it by hand in HomeBank and move it above the broader rule if you "
                    "want the more specific category.",
                    file=sys.stderr,
                )
            elif verbose:
                print(f"  [skip] {label}: {reason}")
            continue

        master_pay: int | None = None
        payee_raw = temp_asg.attrib.get("payee")
        if payee_raw:
            tpay = int(payee_raw)
            master_pay = ensure_payee(tpay)
            if master_pay is None:
                print(f"  warning: skip {pattern!r} — unknown payee {tpay}", file=sys.stderr)
                rules_skipped += 1
                continue

        flags = "260" if temp_asg.attrib.get("patt") == "1" else "14"
        match_kind = "regex" if flags == "260" else "memo contains"
        detail = (
            f"{match_kind} {pattern!r} → category={describe_category(temp_cat, master_cat)!r}"
        )
        if payee_raw:
            detail += f" payee={temp_pay_names.get(int(payee_raw), master_pay)!r}"
        detail += f" (flags={flags})"

        if dry_run:
            print(f"  [asg] would add: {detail}")
            existing_patterns.append((pattern.upper().strip(), master_cat))
            next_asg_key += 1
            next_pos += 1
            rules_added += 1
            continue

        elem = temp_asg_to_master_elem(
            temp_asg, next_asg_key, next_pos, master_pay, master_cat
        )
        master_root.insert(find_insert_index(master_root, "ope"), elem)
        print(f"  [asg] added key={next_asg_key}: {detail}")
        existing_patterns.append((pattern.upper().strip(), master_cat))
        next_asg_key += 1
        next_pos += 1
        rules_added += 1

    print()
    print(f"Master: {master_path}")
    print(f"Temp:   {temp_path}")
    print(f"Payees added: {payees_added}")
    print(f"Rules added:  {rules_added}")
    print(f"Rules skipped: {rules_skipped}")
    if rules_skipped and not verbose:
        print("  (use --verbose to see skip reasons)")

    if dry_run:
        finalize_for_homebank_v15(master_root)
        errors = validate_homebank_v15(master_root)
        if errors:
            print("\nValidation would fail:")
            for e in errors:
                print(f"  - {e}")
            return 1
        print("\nDry run — validation passed, no file written.")
        return 0

    out = output_path or master_path
    return write_master(out, master_root, backup=(out == master_path))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Merge temp-category-rules.xhb into FinancialRecord.xhb",
    )
    parser.add_argument("--master", type=Path, default=DEFAULT_MASTER)
    parser.add_argument("--temp", type=Path, default=DEFAULT_TEMP)
    parser.add_argument("-o", "--output", type=Path, default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--repair",
        action="store_true",
        help="Only normalize xhb for HomeBank v1.5 (no new inserts)",
    )
    parser.add_argument("--verbose", action="store_true", help="Log skipped rules")
    args = parser.parse_args()
    return merge(
        args.master,
        args.temp,
        args.output,
        args.dry_run,
        args.repair,
        args.verbose,
    )


if __name__ == "__main__":
    raise SystemExit(main())
