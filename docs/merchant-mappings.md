# Adding merchant mappings

`align_temp_category_rules.py` only knows the merchants listed in
`SEARCHTEXT_TO_CATEGORY` in `category_rules_data.py`. When an export contains
a merchant it doesn't recognize, the script lists it and stops:

```
Unmapped merchants (add to SEARCHTEXT_TO_CATEGORY in category_rules_data.py):
  'BLUE BANANA MARKET #12'
SystemExit: 1 merchant(s) have no category mapping
```

## The table

```python
SEARCHTEXT_TO_CATEGORY: list[tuple[str, int, str]] = [
    # (pattern,           category key, label)
    ("COSTCO GAS",        123,          "Gasoline"),
    ("COSTCO WHOLESALE",  128,          "Groceries"),
    ...
]
```

| Field | Meaning |
|---|---|
| pattern | Text to look for in the merchant `<NAME>`. Case-insensitive "contains". It also becomes the HomeBank rule's match text. |
| category key | The `key` of a `<cat>` in **your** `FinancialRecord.xhb` |
| label | A readable note for you. The code ignores it, but keep it in step with the key so mistakes are easy to spot |

The payee for each pattern comes from the same pattern. See [Payee names](#payee-names).

## Steps

1. **Find the category key.** Search your master file:

   ```bash
   grep -n '<cat ' FinancialRecord.xhb | grep -i grocer
   # <cat key="128" parent="120" flags="0" name="Groceries"/>
   ```

   The comment block at the bottom of `temp-category-rules.xhb` also lists
   the keys used last time, with their full paths.

2. **Choose a pattern.** It should be the part of the name that stays the same
   across transactions. Drop store numbers and locations:

   | Raw `<NAME>` | Good pattern |
   |---|---|
   | `BLUE BANANA MARKET #12` | `BLUE BANANA` |
   | `SHELL C01194 TORONTO` | `SHELL ` (the trailing space avoids matching `SHELLY'S`) |
   | `AMZN Mktp CA*2K4…` | `AMZN Mktp` |

3. **Put it in the right place.** The first matching entry wins, so specific
   patterns must come **before** broad ones. `COSTCO GAS` must come before any
   bare `COSTCO`.

4. **Check the payee name.** If the default made from the pattern looks wrong,
   add a `PAYEE_NAMES` entry (see [Payee names](#payee-names)).

5. **Run the generator again.** It also checks that every key exists in the
   master:

   ```
   ValueError: Category key 999 (Groceries) missing from master
   ```

## Payee names

Every rule also assigns a **payee**. The convention:

- **One payee per pattern, not per raw merchant string.** `COSTCO WHOLESALE W531`
  and `COSTCO WHOLESALE W1168` both match `COSTCO WHOLESALE`, so both get the
  payee `Costco Wholesale`. Store numbers and cities never appear in payee names.
- **The default name is the pattern, cleaned up.** Stray `* / -` and spaces at
  the ends are trimmed. ALL-CAPS text is title-cased (`MAGNOLIA DENTAL` →
  `Magnolia Dental`, `WENDY'S` → `Wendy's`). Mixed case is kept as typed
  (`eBay`, `Farm to Paw`).
- **`PAYEE_NAMES` overrides the default** when the pattern doesn't make a good
  name. Use it for acronyms, brand spelling, or several patterns that are really
  one payee:

  ```python
  PAYEE_NAMES: dict[str, str] = {
      "LCBO/": "LCBO",                   # acronym, trailing slash
      "MCDONALD": "McDonald's",          # brand spelling
      "UBERTRIP": "Uber",                # two patterns ...
      "UBER *TRIP": "Uber",              # ... one payee
      "SHANNON & RICHARD": "No Frills",  # franchise name → chain
      "BIGCOUNTRYR": "Big Country Raw",  # truncated bank text → real name
  }
  ```

  Keys must be spelled **exactly** like the pattern in
  `SEARCHTEXT_TO_CATEGORY`, including trailing spaces such as `"IKEA "`.
- **Names are matched to existing payees ignoring case.** If
  `FinancialRecord.xhb` already has a payee `Costco Wholesale`, the merge
  reuses it instead of creating a second one. Don't rename payees in HomeBank
  without updating `PAYEE_NAMES` to match. Otherwise the next run creates the
  old name again.

Preview the payee name for every pattern:

```bash
python3 -c "
from category_rules_data import SEARCHTEXT_TO_CATEGORY as T, payee_name_for_pattern as f
for p, _, _ in T: print(f'{p!r:34} -> {f(p)}')"
```

When you add a mapping, check its line in that output. If the name looks
wrong (`Bmo Food`, `Ifixit`, `Lcbo`), add a `PAYEE_NAMES` entry.

## Tips

- Need a brand-new category? Create it in HomeBank first (**Manage >
  Categories**), save, then use its key here. Category keys belong to
  `FinancialRecord.xhb`, which is the source of truth.
- Check that labels and keys agree:

  ```bash
  python3 -c "
  from category_rules_data import SEARCHTEXT_TO_CATEGORY as T
  from collections import defaultdict
  d = defaultdict(set)
  for _, k, l in T: d[k].add(l)
  print({k: v for k, v in d.items() if len(v) > 1} or 'consistent')"
  ```
