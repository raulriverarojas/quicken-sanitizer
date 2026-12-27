# File formats

## Inputs

### Bank export: `.qfx` (Quicken) and `.qbo` (QuickBooks)

Both are **OFX 1.x SGML**: a plain-text header followed by tag-based markup in
which most value tags have no closing tag. Each transaction is a `<STMTTRN>`
block:

```
OFXHEADER:100
DATA:OFXSGML
...
<OFX>
  ...
  <BANKACCTFROM>   (or <CCACCTFROM> for credit cards)
    <BANKID>003
    <ACCTID>4512345678901234
  ...
  <BANKTRANLIST>
    <STMTTRN>
      <TRNTYPE>DEBIT
      <DTPOSTED>20261201120000
      <TRNAMT>-54.32
      <FITID>2026120100001
      <NAME>COSTCO WHOLESALE W531
      <MEMO>...
    </STMTTRN>
    ...
```

| Tag | Used by | Notes |
|---|---|---|
| `<NAME>` | rule generator | Merchant name. This is the only field the rule generator reads |
| `<ACCTID>`, `<BANKID>`, `<ACCID>`, `<USERKEY>` | sanitizer | Masked |
| `<FITID>` | sanitizer (QBO mode) | Transaction ID that HomeBank uses to spot duplicates. Partly masked in QBO mode only |
| `<DTPOSTED>`, `<TRNAMT>`, `<MEMO>`, `<PAYEE>`, `<DESC>`, `<INTU.BID>` | — | Never changed |

The format is detected from the file extension. Override it with `--format`
in `align_temp_category_rules.py`.

### Master file: `FinancialRecord.xhb`

Your real HomeBank file. It's UTF-8 XML with root `<homebank v="1.5">`, which
is the *file-format* version that HomeBank 5.x writes, not the app version.
This project depends on these elements:

```xml
<cat key="128" parent="120" flags="0" name="Groceries"/>
<asg key="1" flags="14" pos="1" name="COSTCO" amount="0" category="128" payee="2"/>
<pay key="2" name="Costco Wholesale"/>
<ope date="..." amount="-54.32" account="1" payee="2" category="128" wording="..."/>
```

It is the **source of truth for categories**: category keys elsewhere must
point at `<cat>` keys in this file.

## Outputs

### Redacted export

Same format and line layout as the input, with values masked in place (same
length, so the structure stays valid):

| Mode | Tags | Rule | Example |
|---|---|---|---|
| QFX (default) | `ACCTID BANKID ACCID USERKEY CHECKNUM REFNUM ADDRESS CITY STATE POSTALCODE PHONE EMAIL` | keep the first 4 characters, replace the rest with `0` | `4512345678901234` → `4512000000000000` |
| QBO (`--qbo`) | `ACCID ACCTID FITID` | replace the first 12 **digits** with `0` | `4512345678901234` → `0000000000001234` |
| QBO (`--qbo`) | `USERKEY` | replace everything with `0` | `abc123` → `000000` |

### Staging file: `temp-category-rules.xhb`

Written by `align_temp_category_rules.py` and read by the merge script.
**It's not meant to be opened in HomeBank.** It has no categories, and its rules
use the older `searchtext` style, which HomeBank v1.5 won't load.

```xml
<?xml version="1.0"?>
<homebank v="1.5">
  <properties>
    <prop key="account.base" name="Default currency">CAD</prop>
  </properties>

  <pay key="1" name="Costco Wholesale"/>

  <!-- field 1 = memo/wording; exact 0 = "contains" -->
  <asg key="1" name="Costco Wholesale" exact="0" field="1"
       searchtext="COSTCO WHOLESALE" payee="1" category="128"/>

  <!-- FinancialRecord category keys used above:
       128: Food > Groceries
  -->
</homebank>
```

- `pay key`: local to this file. The merge maps it to a master payee by name.
- `asg category`: a **master** `<cat>` key.
- `pay name`: the canonical payee name, one per pattern (see
  [Payee names](merchant-mappings.md#payee-names)). Several rules can share one
  payee.
- `asg name`: the payee name, used only in log output.
- `asg searchtext`: the match pattern.

### Updated master: `FinancialRecord.xhb` (+ `.bak`)

The merge rewrites the master with one element per line and in this section
order:

```
properties → cur → account → cat → asg → pay → ope → fav → tag → (anything else)
```

New rules are written in the v1.5 form:

```xml
<asg key="57" flags="14" pos="57" name="COSTCO WHOLESALE" amount="0" category="128" payee="9" />
```

| Attribute | Meaning |
|---|---|
| `key` | Unique rule ID |
| `pos` | Position in the rule order (new rules go last) |
| `flags` | `14` = plain "memo contains" match. `260` = regular expression (when the staging rule had `patt="1"`) |
| `name` | **The match pattern** (in v1.5 this is not a label) |
| `amount` | Always `0` (no amount condition) |
| `category`, `payee` | Master keys to assign |

Before writing, the file is checked for:

- no `searchtext`, `field`, `exact` or `patt` attributes on any `<asg>`
- `flags` is `14` or `260`, `amount` is present, `name` is not empty
- every `<asg>` category or payee points at a key that exists
- `<pay>` sits after the last `<asg>` and before the first `<ope>`
- no duplicate keys among `cat`, `pay`, `asg` or `account`

If any check fails, the file is not written.
