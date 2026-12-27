# quicken-sanitizer

Small Python tools that turn your bank's Quicken/QuickBooks transaction exports
into categorization rules for [HomeBank](https://www.gethomebank.org/), and
keep your HomeBank file valid while doing it.

It does three things:

1. **Sanitize:** masks account numbers and other personal details in `.qfx` /
   `.qbo` exports so they can be shared or kept around safely.
2. **Generate rules:** reads the merchant names from an export, maps each one
   to a category in your HomeBank file, and writes a staging file of payees and
   auto-assignment rules. Payees get clean names, one per store or chain
   (`Costco Wholesale`, not `Costco Wholesale W531 Guelph On`). See
   [Payee names](docs/merchant-mappings.md#payee-names).
3. **Merge:** adds those payees and rules to your main HomeBank file
   (`FinancialRecord.xhb`) without creating duplicates. It validates the result
   for HomeBank's v1.5 file format and takes a backup before writing.

```
bank export (.qfx / .qbo)
   │  quicken_sanitizer.py                      → <name>_redacted.qfx / .qbo
   ▼
redacted export
   │  align_temp_category_rules.py              → temp-category-rules.xhb
   ▼
staging rules
   │  merge_new_category_rules_into_master.py   → FinancialRecord.xhb (+ .bak)
   ▼
open FinancialRecord.xhb in HomeBank, import the export, Run Auto Assignments
```

## Requirements

- Python 3.9 or newer (standard library only, nothing to install)
- HomeBank 5.x, whose files use the `<homebank v="1.5">` format
- Your HomeBank file, saved as `FinancialRecord.xhb` in this folder. It is
  git-ignored on purpose.

## Quick start

```bash
# 1. Mask personal details (add --qbo for QuickBooks .qbo files)
python3 quicken_sanitizer.py cibc-2026.qfx
#    -> cibc-2026_redacted.qfx

# 2. Build payees + rules from the merchant names
python3 align_temp_category_rules.py --source cibc-2026_redacted.qfx
#    -> temp-category-rules.xhb
#    If it lists "Unmapped merchants", add them to category_rules_data.py and re-run.

# 3. Preview the merge, then do it
python3 merge_new_category_rules_into_master.py --dry-run --verbose
python3 merge_new_category_rules_into_master.py
#    -> FinancialRecord.xhb updated, FinancialRecord.xhb.bak written
```

Then open `FinancialRecord.xhb` in HomeBank, import the export
(**File > Import**), and run **Transactions > Auto. Assignments** if it doesn't
run on import.

## Scripts

| Script | What it does |
|---|---|
| `quicken_sanitizer.py` | Masks account IDs, check/reference numbers and contact details in a `.qfx` or `.qbo` file |
| `align_temp_category_rules.py` | Builds `temp-category-rules.xhb` (payees and rules) from an export's merchant names, or from the memos of uncategorized transactions in a HomeBank file |
| `merge_new_category_rules_into_master.py` | Merges the staging file into `FinancialRecord.xhb`. Also has `--repair` |
| `set_transaction_category.py` | Sets a category directly on specific transactions (one-offs such as e-transfers) without creating a rule |
| `fix_homebank_xhb.py` | Repairs an `.xhb` so HomeBank v1.5 will open it (rule format, section order) |
| `find_redundant_categories.py` | Lists categories no transaction uses, and can write a copy without them |
| `category_rules_data.py` | **You edit this file.** It holds the merchant-pattern → category table (`SEARCHTEXT_TO_CATEGORY`) and payee name overrides (`PAYEE_NAMES`) |
| `ofx_merchants.py`, `homebank_xhb_io.py` | Shared helpers (OFX parsing, XHB read/validate/write) |

## Guides

- [Step-by-step workflow](docs/workflow.md): processing a new bank export from start to finish
- [Categorizing existing transactions](docs/workflow.md#categorizing-transactions-already-in-homebank): cleaning up uncategorized transactions already in HomeBank
- [Adding merchant mappings](docs/merchant-mappings.md): teaching the tool new merchants and setting payee names
- [File formats](docs/file-formats.md): the input and output files, field by field
- [Maintenance](docs/maintenance.md): repairing a file HomeBank won't open, and cleaning up unused categories
- [HomeBank background](home_bank_context.md): how HomeBank categories and auto-assignment work in general

## Limitations

- Only `.qfx` and `.qbo` (OFX) exports are supported. CSV, QIF and plain OFX
  are not, even though `.gitignore` lists them.
- Rules match on the transaction memo/wording as plain "contains" text.
- The merge only adds things. It never removes or edits existing rules, payees
  or categories in `FinancialRecord.xhb`.

## Privacy

Exports (`*.qfx`, `*.qbo`, `*.qif`, `*.ofx`, `*.csv`) and `FinancialRecord.*`
are git-ignored. Check `git status` before you commit. The sanitizer keeps
merchant names, memos, amounts and dates, because HomeBank needs them for
import. A redacted file still shows *what* you spent money on.
