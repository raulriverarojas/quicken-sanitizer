"""
HomeBank v1.5 .xhb read/write helpers.

FinancialRecord uses <homebank v="1.5"> with legacy assignment rules:
  <asg key="N" flags="14" pos="N" name="PATTERN" category="C" payee="P" amount="0" />

v1.5 rejects searchtext/field/exact on disk and breaks if <pay> sits before <asg>.
"""

from __future__ import annotations

import html
import xml.etree.ElementTree as ET
from pathlib import Path

# XHB *file format* version written in <homebank v="...">. This is not the
# HomeBank application version (e.g. 5.8.6), which is a separate number.
HOMEBANK_FILE_VERSION = "1.5"

V15_FORBIDDEN_ASG_ATTRS = frozenset({"searchtext", "field", "exact", "patt"})

# Section order for direct children of <homebank> (pay after asg, before ope)
V15_SECTION_ORDER = (
    "properties",
    "cur",
    "account",
    "cat",
    "asg",
    "pay",
    "ope",
    "fav",
    "tag",
)


def rule_pattern(elem: ET.Element) -> str:
    if "searchtext" in elem.attrib:
        return html.unescape(elem.attrib["searchtext"])
    return html.unescape(elem.attrib.get("name", ""))


def asg_flags(elem: ET.Element) -> str:
    existing = elem.attrib.get("flags")
    if existing in ("14", "260"):
        return existing
    if elem.attrib.get("patt") == "1":
        return "260"
    return "14"


def normalize_asg_v15(elem: ET.Element) -> bool:
    """Convert one <asg> to v1.5 format. Returns True if changed."""
    needs = (
        any(a in elem.attrib for a in V15_FORBIDDEN_ASG_ATTRS)
        or "flags" not in elem.attrib
        or "amount" not in elem.attrib
    )
    if not needs:
        return False

    pattern = rule_pattern(elem)
    key = elem.attrib["key"]
    pos = elem.attrib.get("pos", key)
    flags = asg_flags(elem)
    category = elem.attrib.get("category")
    payee = elem.attrib.get("payee")

    elem.attrib.clear()
    elem.attrib.update(
        {
            "key": key,
            "flags": flags,
            "pos": pos,
            "name": pattern,
            "amount": "0",
        }
    )
    if category:
        elem.attrib["category"] = category
    if payee:
        elem.attrib["payee"] = payee
    return True


def normalize_all_asg_v15(root: ET.Element) -> int:
    return sum(normalize_asg_v15(a) for a in root.iter("asg"))


def reorder_sections_v15(root: ET.Element) -> None:
    """Order: metadata/accounts/categories → asg → pay → ope → rest."""
    buckets: dict[str, list[ET.Element]] = {t: [] for t in V15_SECTION_ORDER}
    buckets["_other"] = []

    for child in list(root):
        root.remove(child)
        if child.tag in buckets:
            buckets[child.tag].append(child)
        else:
            buckets["_other"].append(child)

    for tag in V15_SECTION_ORDER:
        for elem in buckets[tag]:
            root.append(elem)
    for elem in buckets["_other"]:
        root.append(elem)


def format_element(elem: ET.Element) -> str:
    parts = [f"<{elem.tag}"]
    for k, v in elem.attrib.items():
        escaped = (
            v.replace("&", "&amp;")
            .replace('"', "&quot;")
            .replace("<", "&lt;")
        )
        parts.append(f'{k}="{escaped}"')
    parts.append("/>")
    return " ".join(parts)


def rebuild_file(root: ET.Element) -> str:
    """Serialize with v1.5 section order and one element per line."""
    reorder_sections_v15(root)
    lines = ['<?xml version="1.0"?>']
    homebank_attrs = " ".join(f'{k}="{v}"' for k, v in root.attrib.items())
    lines.append(f"<homebank {homebank_attrs}>")
    for child in root:
        lines.append(format_element(child))
    lines.append("</homebank>")
    return "\n".join(lines) + "\n"


def validate_homebank_v15(root: ET.Element) -> list[str]:
    """Return human-readable validation errors (empty if OK)."""
    errors: list[str] = []

    if root.tag != "homebank":
        errors.append(f"root must be <homebank>, got <{root.tag}>")
        return errors

    children = list(root)
    if not children:
        errors.append("empty <homebank> element")
        return errors

    # Section order: first ope must come after last asg; pay between asg and ope
    tags = [c.tag for c in children]
    try:
        last_asg = max(i for i, t in enumerate(tags) if t == "asg")
        first_ope = min(i for i, t in enumerate(tags) if t == "ope")
    except ValueError:
        last_asg = -1
        first_ope = len(tags)

    if "pay" in tags:
        first_pay = min(i for i, t in enumerate(tags) if t == "pay")
        last_pay = max(i for i, t in enumerate(tags) if t == "pay")
        if last_asg >= 0 and first_pay < last_asg:
            errors.append(
                "<pay> must not appear before the last <asg> (HomeBank v1.5)"
            )
        if first_ope < len(tags) and last_pay > first_ope:
            errors.append("<pay> must appear before <ope> transactions")

    cat_keys = {int(c.attrib["key"]) for c in root.iter("cat")}
    pay_keys = {int(p.attrib["key"]) for p in root.iter("pay")}

    for asg in root.iter("asg"):
        key = asg.attrib.get("key", "?")
        bad = V15_FORBIDDEN_ASG_ATTRS & set(asg.attrib)
        if bad:
            errors.append(f"asg key={key}: forbidden attributes {sorted(bad)}")
        if "flags" not in asg.attrib:
            errors.append(f"asg key={key}: missing required flags")
        elif asg.attrib["flags"] not in ("14", "260"):
            errors.append(f"asg key={key}: invalid flags={asg.attrib['flags']!r}")
        if "amount" not in asg.attrib:
            errors.append(f"asg key={key}: missing amount=\"0\"")
        if "name" not in asg.attrib or not asg.attrib["name"].strip():
            errors.append(f"asg key={key}: missing match pattern in name")
        if "category" in asg.attrib:
            ck = int(asg.attrib["category"])
            if ck not in cat_keys:
                errors.append(f"asg key={key}: unknown category={ck}")
        if "payee" in asg.attrib:
            pk = int(asg.attrib["payee"])
            if pk not in pay_keys:
                errors.append(f"asg key={key}: unknown payee={pk}")

    for tag in ("cat", "pay", "asg", "account"):
        seen: set[str] = set()
        for elem in root.iter(tag):
            k = elem.attrib.get("key")
            if not k:
                errors.append(f"{tag} missing key attribute")
                continue
            if k in seen:
                errors.append(f"duplicate {tag} key={k}")
            seen.add(k)

    return errors


def finalize_for_homebank_v15(root: ET.Element) -> int:
    """Normalize assignments and section order. Returns count of asg fixed."""
    fixed = normalize_all_asg_v15(root)
    reorder_sections_v15(root)
    return fixed


def write_homebank_v15(path: Path, root: ET.Element) -> list[str]:
    """
    Finalize, validate, and write a v1.5-compatible xhb file.
    Returns validation errors (empty on success).
    """
    finalize_for_homebank_v15(root)
    errors = validate_homebank_v15(root)
    if errors:
        return errors
    path.write_text(rebuild_file(root), encoding="UTF-8")
    return []
