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
    ("SAN FRANCESCO", 126, "Dining Out"),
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
    # ---- Added 2026-12-26 from BMO credit card export (reviewed and confirmed) ----
    # Bank / card
    ("PAYMENT RECEIVED - THANK YOU", 28, "Credit Card Payments/Transfers"),
    ("CASH ADVANCE FEE", 7, "Service charge"),
    ("INTEREST ADVANCES", 7, "Service charge"),
    ("Cashback/Remises", 59, "Income/Interest"),
    # Groceries
    ("FRESHCO", 128, "Groceries"),
    ("ZEHRS", 128, "Groceries"),
    ("FOOD BASICS", 128, "Groceries"),
    ("AMERICA LATINA GROCERY", 128, "Groceries"),
    ("BARB'S PRODUCE", 128, "Groceries"),
    ("FRESH BOX MARKET", 128, "Groceries"),
    ("SHANNON & RICHARD", 128, "Groceries"),  # NOFRILLS franchise
    ("DRIVER'S MARKET", 128, "Groceries"),
    ("GIANT TIGER", 131, "NeededItems"),
    # Uber (UBEREATS before trip patterns)
    ("UBEREATS", 126, "Dining Out"),
    ("UBERTRIP", 121, "Uber"),
    ("UBER *TRIP", 121, "Uber"),
    # Dining out / fast food / snacks / drinks
    ("REAL DEAL SPORTS BAR", 126, "Dining Out"),
    ("MINHS", 126, "Dining Out"),
    ("TONYS PIZZA", 126, "Dining Out"),
    ("EQUATOR COFFEES", 126, "Dining Out"),
    ("PHO HYUNH HIEP", 126, "Dining Out"),
    ("II CASARO", 126, "Dining Out"),
    ("COCHINITA", 126, "Dining Out"),
    ("HINODEYA RAMEN", 126, "Dining Out"),
    ("BENDICION DE DIOS", 126, "Dining Out"),
    ("NIPPON CURRY", 126, "Dining Out"),
    ("LARK CREEK GRILL", 126, "Dining Out"),
    ("TASTE WITH ANDY", 126, "Dining Out"),
    ("HEARTH T1", 126, "Dining Out"),  # airport restaurant
    ("HELMAND KABAB", 126, "Dining Out"),
    ("LUCKY BELLY", 126, "Dining Out"),
    ("BIG TROUBLE", 126, "Dining Out"),
    ("BUKA MARANGA", 126, "Dining Out"),
    ("EGGCETRA", 126, "Dining Out"),
    ("WENDY'S", 127, "Fast Food"),
    ("BOUCHARD'S POUTINERY", 127, "Fast Food"),
    ("SHAH'S HALAL", 127, "Fast Food"),
    ("7 ELEVEN", 129, "Snack"),
    ("7-ELEVEN", 129, "Snack"),
    ("GET WELL", 119, "Drinks"),
    # Transport
    ("CLIPPER TRANSIT", 122, "Public Transit"),
    ("SFMTA", 122, "Public Transit"),
    ("VEO* CHARGE", 122, "Public Transit"),
    ("THE CITY OF GUELPH - T", 122, "Public Transit"),
    ("P-HUB*", 113, "Sports Leagues"),
    ("CAMPUS PARKING", 125, "Parking"),
    ("SPEEDWAY", 123, "Gasoline"),
    ("TURTLE GAS", 123, "Gasoline"),
    ("MASTER MECHANIC", 124, "Automobile Maintenance"),
    ("VALET CAR WASH", 124, "Automobile Maintenance"),
    ("FORTNINE", 51, "Sporting Goods"),
    # Travel & outings
    ("EXPEDIA", 104, "Travel"),
    ("ALOSIM", 104, "Travel"),
    ("ALCATRAZ", 134, "Entertainment"),
    ("MUIR WOODS", 134, "Entertainment"),
    ("GOLDEN STATE WARRI", 50, "Sporting Events"),
    ("TICKETMASTER", 134, "Entertainment"),
    ("GALAXY CINEMAS", 130, "Movies"),
    # Bills, services, subscriptions
    ("PUBLIC MOBILE", 10, "Cell Phone"),
    ("ANTHROPIC", 114, "AI"),
    ("DIGITALOCEAN", 20, "On-line/Internet Service"),
    ("CLOUDFLARE", 20, "On-line/Internet Service"),
    ("POSTEO", 116, "Email"),
    ("VPN*", 117, "VPN"),
    ("PRAGMATIC STUDIO", 30, "Education"),
    ("SQUARE ONE INSURANCE", 63, "Home-owner's/Renter's"),
    # Health
    ("MAGNOLIA DENTAL", 40, "Dental"),
    ("REXALL", 44, "Prescriptions"),
    ("NEW INSIGHTS COUNSELLI", 39, "Health-care"),
    ("SHIFT CONCUSSION", 39, "Health-care"),
    ("GUELPH REHAB", 39, "Health-care"),
    ("THADSHIKA PARTHIPAN", 39, "Health-care"),
    # Pets
    ("GLOBAL PET FOODS", 136, "Cici/Food"),
    ("REN'S PETS", 136, "Cici/Food"),
    ("RENS PETS", 136, "Cici/Food"),
    ("Farm to Paw", 136, "Cici/Food"),
    ("PETLINE INSURANCE", 137, "Cici/Insurance"),
    # Shopping & home
    ("THE HOME DEPOT", 54, "Home Improvement"),
    ("BELGIAN NURSERY", 58, "Plants"),
    ("DOLLAR TREE", 131, "NeededItems"),
    ("BUCK OR TWO", 131, "NeededItems"),
    ("STAPLES", 131, "NeededItems"),
    ("MICHAELS", 37, "Gifts"),
    ("BODY WORKS", 84, "Personal Care"),
    ("MOUNTAINWAREHOUSE", 118, "Clothing"),
    ("THE OUTFITTERS", 118, "Clothing"),
    ("MISSION THRIFT", 118, "Clothing"),
    ("MAGICSHINE", 51, "Sporting Goods"),  # bike lights
    ("Fixed Gear", 51, "Sporting Goods"),  # bike shop
    ("PERPETUAL MOTION", 51, "Sporting Goods"),
    ("Etsy.com", 37, "Gifts"),
    # Other
    ("PAYPAL *JCPINEDA", 134, "Entertainment"),
    ("BIGCOUNTRYR", 136, "Cici/Food"),
    ("Stripe", 73, "Miscellaneous"),
    # ---- Added 2026-12-26 from uncategorized transactions in FinancialRecord.xhb ----
    ("DICEY BUSINESS", 134, "Entertainment"),
    ("COLUMBUS TORONTO", 129, "Snack"),
    ("CONVENIENCE 4 U", 128, "Groceries"),
    ("POUTINE SUPREM", 127, "Fast Food"),
    ("ANNUAL CARD FEE", 7, "Service charge"),  # also matches ANNUAL CARD FEE REBATE
    ("CANADA GST", 91, "Taxes"),
    ("FAMOUS PLAYER", 130, "Movies"),
    ("AMZ N MKTP", 131, "NeededItems"),  # BMO chequing spelling of Amazon
    ("JUST LIKE HOME COIN", 57, "House Cleaning"),
    ("SONIC UNYON", 134, "Entertainment"),
]


# Payee name overrides, keyed by the exact pattern in SEARCHTEXT_TO_CATEGORY.
# Patterns not listed here get their payee name from the pattern itself
# (see payee_name_for_pattern). Give several patterns the same name to share a payee.
PAYEE_NAMES: dict[str, str] = {
    # Bank / card (several patterns share one payee)
    "PAYMENT THANK YOU": "Credit Card Payment",
    "PAYMENT RECEIVED - THANK YOU": "Credit Card Payment",
    "PURCHASE INTEREST": "Card Interest",
    "INTEREST REVERSAL": "Card Interest",
    "INTEREST ADVANCES": "Card Interest",
    "TRSF FROM/DE ACCT": "Account Transfer",
    "Cashback/Remises": "Cashback Rewards",
    # Grocery chains and franchises
    "IC* COSTCO BY INSTACAR": "Instacart",
    "COSIMO'S NO FRILLS": "No Frills",
    "JEFF'S NF": "No Frills",
    "SHANNON & RICHARD": "No Frills",
    "HELLOFRESH": "HelloFresh",
    "CHEFS PLATE": "Chefs Plate",
    "WALMART.CA": "Walmart",
    "WAL-MART": "Walmart",
    # Transport
    "ESSO CIRCLE K": "Esso",
    "ONROUTE": "ONroute",
    "PRESTO AUTO": "Presto",
    "PRESTO FARE": "Presto",
    "BIKE SHARE": "Bike Share Toronto",
    "UBERTRIP": "Uber",
    "UBER *TRIP": "Uber",
    "UBEREATS": "Uber Eats",
    "SFMTA": "SFMTA Muni",
    "VEO* CHARGE": "Veo",
    "THE CITY OF GUELPH - T": "City of Guelph",
    "FORTNINE": "FortNine",
    # Bills, sports, outings
    "TSCC 2957": "TSCC 2957",
    "CITY OF MISSISSAUGA": "City of Mississauga",
    "10TH PLANE": "10th Plane",
    "FEVER* PURSUIT": "Pursuit (Fever)",
    "MECP-AWENDA": "Awenda Provincial Park",
    "MNR-FISH": "Ontario Fishing Licence",
    "AZORES AIR": "Azores Airlines",
    "GOLDEN STATE WARRI": "Golden State Warriors",
    "PAYPAL *JCPINEDA": "PayPal (JCPINEDA)",
    # Food & drink
    "LCBO/": "LCBO",
    "GREAT LAKES BREWER": "Great Lakes Brewery",
    "MCDONALD": "McDonald's",
    "WENDYS": "Wendy's",
    "KELSEY": "Kelsey's",
    "CHUCKS ROADHOUSE": "Chuck's Roadhouse",
    "BMO FOOD": "BMO Food",
    "BURGERLAB": "BurgerLab",
    "7 ELEVEN": "7-Eleven",
    "II CASARO": "Il Casaro",
    "TONYS PIZZA": "Tony's Pizza Napoletana",
    "BENDICION DE DIOS": "Bendicion de Dios",
    "TASTE WITH ANDY": "Taste with Andy",
    "HEARTH T1": "Hearth (Pearson T1)",
    # Pets
    "PETSMART": "PetSmart",
    "MEADOWVALE ANIMAL": "Meadowvale Animal Hospital",
    "GLEN ERIN ANIMAL": "Glen Erin Animal Hospital",
    "RENS PETS": "Ren's Pets",
    "BIGCOUNTRYR": "Big Country Raw",
    # Health
    "LIFELABS": "LifeLabs",
    "NEW INSIGHTS COUNSELLI": "New Insights Counselling",
    "SHIFT CONCUSSION": "Shift Concussion Management",
    "GUELPH REHAB": "Guelph Rehab Centre",
    # Shopping, home, services
    "IKEA ": "IKEA",
    "HOMESENSE": "HomeSense",
    "MIMICO HM HDW": "Mimico Home Hardware",
    "TEMU.COM": "Temu",
    "FLORIST.CA": "Florist.ca",
    "IFIXIT": "iFixit",
    "SIMPLEAPPLY": "SimpleApply",
    "AMZN Mktp": "Amazon",
    "Etsy.com": "Etsy",
    "BUCK OR TWO": "Buck or Two",
    "BODY WORKS": "Bath & Body Works",
    "MOUNTAINWAREHOUSE": "Mountain Warehouse",
    "MISSION THRIFT": "Mission Thrift Store",
    "ALOSIM": "aloSIM",
    "DIGITALOCEAN": "DigitalOcean",
    "VPN*": "VPN",
    "PRAGMATIC STUDIO": "The Pragmatic Studio",
    "AMZ N MKTP": "Amazon",
    "ANNUAL CARD FEE": "Card Fees",
    "CANADA GST": "GST/HST Credit",
    "FAMOUS PLAYER": "Famous Players",
    "POUTINE SUPREM": "The Poutine Supreme",
    "JUST LIKE HOME COIN": "Just Like Home Coin Laundry",
    "SONIC UNYON": "Sonic Unyon Records",
}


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


def _smart_title(text: str) -> str:
    """Title-case ALL CAPS / lowercase text; leave mixed case (eBay, AMZN Mktp) alone."""
    if not (text.isupper() or text.islower()):
        return text
    titled = text.title()
    # str.title() capitalizes after apostrophes ("Mcdonald'S"); undo that.
    return re.sub(r"'([A-Z])\b", lambda m: "'" + m.group(1).lower(), titled)


def payee_name_for_pattern(pattern: str) -> str:
    """
    Canonical payee name for a rule pattern.

    One payee per pattern (not per raw merchant string), so every Costco Wholesale
    store number maps to the same payee. Uses PAYEE_NAMES when the pattern has an
    override, otherwise the pattern itself with stray punctuation trimmed and
    title-cased.
    """
    if pattern in PAYEE_NAMES:
        return PAYEE_NAMES[pattern]
    return _smart_title(pattern.strip(" */-"))


def generate_payees_and_rules(
    merchants: list[str],
    fr_cats: dict[int, str],
) -> tuple[list[tuple[int, str]], list[tuple[str, str, int, int]]]:
    """
    Build payee and rule lists from unique merchants.

    One rule per matched pattern (merchants sharing a pattern share the rule) and
    one payee per canonical payee name (patterns may share a payee via PAYEE_NAMES).
    Returns (payees, rules) where rules are (label, searchtext, payee_key, category_key).
    """
    payees: list[tuple[int, str]] = []
    payee_by_norm: dict[str, int] = {}
    rules: list[tuple[str, str, int, int]] = []
    seen_patterns: set[str] = set()

    for merchant in merchants:
        pattern, cat_key, _path = match_category(merchant, fr_cats)
        if pattern in seen_patterns:
            continue
        seen_patterns.add(pattern)
        payee_name = payee_name_for_pattern(pattern)
        norm = payee_name.casefold()
        if norm not in payee_by_norm:
            key = len(payees) + 1
            payees.append((key, payee_name))
            payee_by_norm[norm] = key
        rules.append((payee_name, pattern, payee_by_norm[norm], cat_key))

    return payees, rules
