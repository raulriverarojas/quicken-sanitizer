# HomeBank Categorization & Auto-Assignment Rules

## How Categorization Works

HomeBank uses a **rule-based system** for automatic categorization — there is no AI or machine learning involved. It is entirely driven by rules you define manually.

HomeBank provides default categories (groceries, utilities, entertainment, etc.) and supports custom categories via Manage > Categories. Categories support **subcategories** using colon-separated notation, e.g. `Bills:Cell Phone`.

---

## How Automatic Assignment Works

Rules are defined via **Tools > Auto. Assignments**. Each rule has:
- A **condition** — what field to look at and what text to match
- An **action** — what payee and/or category to assign

Rules run automatically on import, or manually via "Run Auto Assignments".

**Important behavior:** HomeBank will only assign a payee/category to a transaction if **both fields are currently empty**. Transactions with an existing payee (e.g. from an OFX/QIF import) will not be overridden by default.

---

## File Format

Everything — categories, assignment rules, payees, accounts, and transactions — is stored in a **single `.xhb` file**. This file is plain **UTF-8 XML**, readable in any text editor, and is **fully cross-platform** (Windows, Linux, macOS). Files are forward-compatible (older files open in newer HomeBank versions) but not backward-compatible.

Default file location:
- **Linux/macOS:** `$HOME/<filename>.xhb`
- **Windows:** `Documents and Settings\<filename>.xhb`

---

## XHB File Structure Overview

The XHB file contains these XML element types:

| Element | Description |
|---|---|
| `<properties>` | File-level metadata |
| `<account>` | Bank accounts |
| `<pay>` | Payees (referenced by integer key) |
| `<cat>` | Categories and subcategories (referenced by integer key) |
| `<asg>` | Auto-assignment rules |
| `<ope>` | Transactions (operations) |
| `<fav>` | Scheduled/template transactions |
| `<tag>` | Tags |

---

## `<asg>` Element — Auto-Assignment Rule Syntax

```xml
<asg key="1" name="Grocery stores" exact="0" field="2" searchtext="TESCO" payee="5" category="12"/>
```

### Attributes

| Attribute | Type | Description |
|---|---|---|
| `key` | integer | Unique ID for this rule |
| `name` | string | Human-readable label for the rule |
| `exact` | 0 or 1 | `0` = substring match, `1` = exact match |
| `field` | integer | Which transaction field to match (see below) |
| `searchtext` | string | The text to search for |
| `payee` | integer | Key of the `<pay>` element to assign |
| `category` | integer | Key of the `<cat>` element to assign |

### `field` Values

| Value | Matches against |
|---|---|
| `1` | Memo / wording |
| `2` | Payee name |
| `3` | Info field (older versions) |

### Regex Support (newer versions)

Newer HomeBank versions support a `patt` attribute for regex matching:

```xml
<asg key="4" name="Any Amazon" exact="0" field="1" patt="1" searchtext="AMAZON(.COM)?" payee="4" category="2"/>
```

When `patt="1"`, the `searchtext` value is treated as a regular expression instead of a plain substring.

---

## Full Annotated XHB Example

```xml
<?xml version="1.0"?>
<homebank v="1.3">

  <!-- Payees — referenced by integer key -->
  <pay key="1" name="Walmart"/>
  <pay key="2" name="Shell Gas Station"/>
  <pay key="3" name="Netflix"/>

  <!-- Categories — parent="0" means top-level -->
  <!-- Subcategories point to their parent's key -->
  <cat key="1" parent="0" flags="0" name="Food"/>
  <cat key="2" parent="1"  flags="0" name="Groceries"/>   <!-- subcategory of Food -->
  <cat key="3" parent="0" flags="0" name="Transport"/>
  <cat key="4" parent="3"  flags="0" name="Fuel"/>        <!-- subcategory of Transport -->
  <cat key="5" parent="0" flags="0" name="Entertainment"/>

  <!-- Auto-assignment rules -->

  <!-- If memo contains "WALMART", assign payee=Walmart, category=Groceries -->
  <asg key="1" name="Walmart rule" exact="0" field="1" searchtext="WALMART" payee="1" category="2"/>

  <!-- If memo contains "SHELL", assign payee=Shell, category=Fuel -->
  <asg key="2" name="Shell rule"   exact="0" field="1" searchtext="SHELL"   payee="2" category="4"/>

  <!-- Exact match on memo "NETFLIX.COM", assign payee=Netflix, category=Entertainment -->
  <asg key="3" name="Netflix rule" exact="1" field="1" searchtext="NETFLIX.COM" payee="3" category="5"/>

  <!-- Regex rule: matches AMAZON or AMAZON.COM -->
  <asg key="4" name="Amazon rule"  exact="0" field="1" patt="1" searchtext="AMAZON(.COM)?" payee="1" category="2"/>

  <!-- Transactions — payee and category filled in by rules above -->
  <ope date="738500" amount="-54.32" account="1" dst_account="0"
       paymode="1" flags="1" payee="1" category="2"
       wording="WALMART SUPERCENTRE 0042" info="" tags=""/>

  <ope date="738501" amount="-80.00" account="1" dst_account="0"
       paymode="1" flags="1" payee="2" category="4"
       wording="SHELL GAS 1194" info="" tags=""/>

</homebank>
```

---

## Key Rules for Consistency

- **All references use integer keys.** `<asg>` stores `category="2"` not `category="Groceries"`. Keys must be consistent across all elements.
- **Rules run in order**, top to bottom. Put more specific rules before broader ones to avoid conflicts.
- **Amounts** are stored as IEEE 64-bit doubles via GLib's `g_ascii_dtostr`.
- **Dates** are stored as GLib Julian day integers (not standard Unix timestamps or ISO dates).
- The file format version (`v="1.3"`) increments when new features are added. Newer versions of HomeBank can open older files, but not vice versa.
- Hand-editing the XML is possible but risky — broken key references can make the file inconsistent or unloadable.