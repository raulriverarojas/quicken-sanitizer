"""Category mappings and merchant → payee/rule generation for temp-category-rules.xhb."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

# (searchtext substring, FinancialRecord cat key, label)
# First match wins — put specific patterns before broad ones.
SEARCHTEXT_TO_CATEGORY: list[tuple[str, int, str]] = [
    # Transfers, bank, payments
    ("PAYMENT THANK YOU", 28, "Credit Card Payments/Transfers"),
    ("PURCHASE INTEREST", 7, "Service charge"),
    ("INTEREST REVERSAL", 7, "Service charge"),
    ("TRSF FROM/DE ACCT", 28, "Credit Card Payments/Transfers"),
    # Groceries & meal kits
    ("COSTCO GAS", 123, "Gasoline"),
    ("COSTCO WHOLESALE", 128, "Groceries"),
    ("IC* COSTCO BY INSTACAR", 128, "Groceries"),
    ("COSIMO'S NO FRILLS", 128, "Groceries"),
    ("JEFF'S NF", 128, "Groceries"),
    ("FRESH PREP", 128, "Groceries"),
    ("HELLOFRESH", 128, "Groceries"),
    ("CHEFS PLATE", 128, "Groceries"),
    ("INSTACART", 128, "Groceries"),
    ("METRO ", 128, "Groceries"),
    ("LONGO'S", 128, "Groceries"),
    ("NO FRILLS", 128, "Groceries"),
    ("SOBEYS", 128, "Groceries"),
    ("BTRUST SUPERMARKET", 128, "Groceries"),
    ("WALMART.CA", 128, "Groceries"),
    ("WAL-MART", 128, "Groceries"),
    # Fuel & transport
    ("SHELL ", 123, "Gasoline"),
    ("PETRO-CANADA", 123, "Gasoline"),
    ("ESSO CIRCLE K", 123, "Gasoline"),
    ("ONROUTE", 123, "Gasoline"),
    ("PRESTO AUTO", 122, "Public Transit"),
    ("PRESTO FARE", 122, "Public Transit"),
    ("BIKE SHARE", 122, "Public Transit"),
    ("PARKSMART", 125, "Parking"),
    ("LYFT ", 121, "Uber"),
    ("INDIGO PARK", 125, "Parking"),
    # Housing & bills
    ("BEANFIELD", 20, "On-line/Internet Service"),
    ("TSCC 2957", 15, "Home-owner's Dues"),
    ("CITY OF MISSISSAUGA", 113, "Sports Leagues"),
    # Sports & fitness
    ("10TH PLANE", 113, "Sports Leagues"),
    ("FEVER* PURSUIT", 113, "Sports Leagues"),
    ("JAVELIN", 113, "Sports Leagues"),
    ("CYCLE TORONTO", 113, "Sports Leagues"),
    # Entertainment & travel
    ("CINEPLEX", 134, "Entertainment"),
    ("Art Gallery of Ontario", 134, "Entertainment"),
    ("MECP-AWENDA", 47, "Other Events"),
    ("MNR-FISH", 47, "Other Events"),
    ("Ideastation", 134, "Entertainment"),
    ("AZORES AIR", 104, "Travel"),
    ("AIRBNB", 104, "Travel"),
    ("LCBO/", 119, "Drinks"),
    # Pets
    ("TAIL BLAZERS", 136, "Cici/Food"),
    ("PETSMART", 136, "Cici/Food"),
    ("PET VALU", 136, "Cici/Food"),
    ("MEADOWVALE ANIMAL", 139, "Cici/Misc"),
    ("GLEN ERIN ANIMAL", 139, "Cici/Misc"),
    ("HAIRY TALES", 139, "Cici/Misc"),
    ("CHEWY", 136, "Cici/Food"),
    # Health
    ("LIFELABS", 43, "Physician"),
    ("SHOPPERS DRUG MART", 44, "Prescriptions"),
    ("B WELL PHARMACY", 44, "Prescriptions"),
    ("M CITY PHARMACY", 44, "Prescriptions"),
    ("FULLSCRIPT", 44, "Prescriptions"),
    # Fast food
    ("MCDONALD", 127, "Fast Food"),
    ("SUBWAY", 127, "Fast Food"),
    ("TIM HORTONS", 127, "Fast Food"),
    ("WENDYS", 127, "Fast Food"),
    ("CINNABON", 127, "Fast Food"),
    ("PIZZA PIZZA", 127, "Fast Food"),
    ("OSMOWS", 127, "Fast Food"),
    ("SAN FRANCESCO", 128, "Dining Out"),
    # Dining
    ("THAI BARN", 126, "Dining Out"),
    ("MOMO DUMPLING", 126, "Dining Out"),
    ("PHO MI 289", 126, "Dining Out"),
    ("STACKED PANCAKE", 126, "Dining Out"),
    ("CAFE MIMICO", 126, "Dining Out"),
    ("EATALY", 126, "Dining Out"),
    ("BMO FOOD", 126, "Dining Out"),
    ("BAKERS BENCH", 126, "Dining Out"),
    ("KELSEY", 126, "Dining Out"),
    ("BRASAS", 126, "Dining Out"),
    ("CHUCKS ROADHOUSE", 126, "Dining Out"),
    ("WOK030", 126, "Dining Out"),
    ("BURGERLAB", 126, "Dining Out"),
    ("VEG ETOBICOKE", 126, "Dining Out"),
    ("WAVEY CEVICHES", 126, "Dining Out"),
    ("GREAT LAKES BREWER", 119, "Drinks"),
    # Shopping & home
    ("IKEA ", 56, "Furnishing"),
    ("CANADIAN TIRE", 54, "Home Improvement"),
    ("HOMESENSE", 131, "NeededItems"),
    ("MIMICO HM HDW", 54, "Home Improvement"),
    ("WINNERS", 118, "Clothing"),
    ("MARSHALLS", 118, "Clothing"),
    ("HOLLISTER", 118, "Clothing"),
    ("DOLLARAMA", 131, "NeededItems"),
    ("TEMU.COM", 131, "NeededItems"),
    ("eBay", 37, "Gifts"),
    ("FLORIST.CA", 37, "Gifts"),
    ("IFIXIT", 131, "NeededItems"),
    ("CURSOR", 114, "AI"),
    ("SIMPLEAPPLY", 73, "Miscellaneous"),
    ("AMZN Mktp", 131, "NeededItems"),
]


def load_financial_record_categories(path: Path) -> dict[int, str]:
    root = ET.parse(path).getroot()
    cats: dict[int, str] = {}
    for elem in root.iter("cat"):
        key = int(elem.attrib["key"])
        name = elem.attrib.get("name", "")
        parent = int(elem.attrib.get("parent", "0"))
        if parent and parent in cats:
            cats[key] = f"{cats[parent]} > {name}"
        else:
            cats[key] = name
    return cats


def match_category(merchant: str, fr_cats: dict[int, str]) -> tuple[str, int, str]:
    """Return (searchtext, cat_key, cat_path) for a merchant NAME string."""
    upper = merchant.upper()
    for pattern, cat_key, label in SEARCHTEXT_TO_CATEGORY:
        if pattern.upper() in upper or pattern in merchant:
            if cat_key not in fr_cats:
                raise ValueError(f"Category key {cat_key} ({label}) missing from master")
            return pattern, cat_key, fr_cats[cat_key]
    raise ValueError(f"No FinancialRecord category mapping for merchant: {merchant!r}")


def payee_display_name(merchant: str) -> str:
    """Human-readable payee from OFX NAME."""
    name = re.sub(r"\s+#\s*\d+.*$", "", merchant).strip()
    name = re.sub(r"\s+\d{3,}.*$", "", name).strip()
    return name.title() if name.isupper() or name.islower() else name


def rule_label_from_merchant(merchant: str, pattern: str) -> str:
    display = payee_display_name(merchant)
    if len(display) > 40:
        return display[:37] + "..."
    return display


def generate_payees_and_rules(
    merchants: list[str],
    fr_cats: dict[int, str],
) -> tuple[list[tuple[int, str]], list[tuple[str, str, int, int]]]:
    """
    Build payee and rule lists from unique merchants.
    Returns (payees, rules) where rules are (label, searchtext, payee_key, category_key).
    """
    payees: list[tuple[int, str]] = []
    payee_by_norm: dict[str, int] = {}
    rules: list[tuple[str, str, int, int]] = []

    for merchant in merchants:
        pattern, cat_key, _path = match_category(merchant, fr_cats)
        payee_name = payee_display_name(merchant)
        norm = payee_name.casefold()
        if norm not in payee_by_norm:
            key = len(payees) + 1
            payees.append((key, payee_name))
            payee_by_norm[norm] = key
        payee_key = payee_by_norm[norm]
        label = rule_label_from_merchant(merchant, pattern)
        rules.append((label, pattern, payee_key, cat_key))

    return payees, rules
