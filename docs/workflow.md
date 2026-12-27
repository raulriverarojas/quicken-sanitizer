# Workflow: processing a new bank export

This guide takes one bank or credit-card export and leaves your HomeBank file
with payees and auto-assignment rules for every merchant in it.

## 0. Prerequisites

- Your HomeBank file is in the project folder as `FinancialRecord.xhb`.
  You can point at another path with `--master`.
- **Close HomeBank** before running the merge. If HomeBank has the file open,
  it will overwrite the merged changes the next time it saves.
- Commit or copy anything you care about. The merge writes a `.bak`, but only
  one, and the next run overwrites it.

## 1. Download the export

In your bank's online banking, download transactions in one of these formats:

- **Quicken / Web Connect** → `.qfx`
- **QuickBooks / Web Connect** → `.qbo`

Save it in the project folder, for example `cibc-2026-12.qfx`.

## 2. Sanitize it

```bash
python3 quicken_sanitizer.py cibc-2026-12.qfx            # QFX
python3 quicken_sanitizer.py bmo-2026-12.qbo --qbo       # QBO
python3 quicken_sanitizer.py cibc-2026-12.qfx -o out.qfx # custom output name
```

The output is `<name>_redacted.<ext>` unless you pass `-o`. The file extension
must match the mode: `.qfx` without `--qbo`, `.qbo` with it. See
[File formats](file-formats.md#redacted-export) for exactly what gets masked.

Sanitizing is optional for the rest of the pipeline, since only merchant names
are used. Do it anyway if the file will be stored, shared or attached anywhere.

## 3. Generate the staging rules

```bash
python3 align_temp_category_rules.py --source cibc-2026-12_redacted.qfx
```

Options:

| Flag | Default | Meaning |
|---|---|---|
| `--source` | (required) | The `.qfx` / `.qbo` export, or a `.xhb` (see [Categorizing transactions already in HomeBank](#categorizing-transactions-already-in-homebank)) |
| `--format` | `auto` | `qfx`, `qbo`, `xhb`, or `auto` (taken from the extension) |
| `--skip-unmapped` | off | List unmapped merchants but still write rules for the mapped ones |
| `--master` | `FinancialRecord.xhb` | Where category keys are checked |
| `--output` | `temp-category-rules.xhb` | Staging file to write (overwritten) |

The script collects every unique `<NAME>` and looks up a category for each one
in `category_rules_data.py`. It writes **one rule per matched pattern**, so
five `LYFT *1 RIDE …` lines become one `LYFT ` rule. It also writes **one payee
per canonical payee name** (see
[Payee names](merchant-mappings.md#payee-names)).

**If it stops with "Unmapped merchants",** nothing was written. Add a pattern
for each listed merchant (see [Adding merchant mappings](merchant-mappings.md))
and run it again.

On success it prints a summary:

```
Wrote temp-category-rules.xhb
  Source: cibc-2026-12_redacted.qfx (qfx, 42 unique merchants)
  Payees: 40
  Rules: 42
  FinancialRecord categories referenced: 15
```

## 4. Preview the merge

```bash
python3 merge_new_category_rules_into_master.py --dry-run --verbose
```

This shows every payee, category and rule that would be added, and why each
skipped rule was skipped. It also runs the v1.5 validation. Nothing is written.

```
  [pay] would add: Costco Gas
  [asg] would add: memo contains 'SHELL ' → category='Transportation > Gasoline' payee='Shell' (flags=14)
  [skip] No Frills: exact match with existing rule 'NO FRILLS'
  warning: skip 'COSTCO GAS' (Transportation > Gasoline) — already covered by broader
           existing rule 'COSTCO', which assigns 'Food > Groceries' instead. ...
```

### How rules are de-duplicated

A new rule is **skipped** when an existing rule already matches every memo it
would match. That means the existing pattern is equal to the new one, or
contained in it:

| Existing rule | New rule | Result |
|---|---|---|
| `NO FRILLS` | `NO FRILLS` | skipped (exact duplicate) |
| `COSTCO` | `COSTCO GAS` | skipped (`COSTCO` already catches it) |
| `SHELL GAS 1194` | `SHELL ` | **added**, because the new rule is broader and catches other Shell stations |

When the skipped rule wanted a **different category** from the existing rule
that covers it, the script always prints a `warning:`, even without
`--verbose`. To get the more specific category, add that rule by hand in
HomeBank (**Manage > Assignments**) and move it above the broader rule.
HomeBank checks rules in order.

## 5. Merge

```bash
python3 merge_new_category_rules_into_master.py
```

| Flag | Meaning |
|---|---|
| `--master PATH` | Master file (default `FinancialRecord.xhb`) |
| `--temp PATH` | Staging file (default `temp-category-rules.xhb`) |
| `-o, --output PATH` | Write somewhere else and leave the master untouched (no backup is made) |
| `--dry-run` | Preview only |
| `--verbose` | Explain every skipped rule |
| `--repair` | Skip the merge and only convert or validate the master for v1.5 (see [Maintenance](maintenance.md)) |

What happens:

1. **Payees:** a payee is added only when a rule that uses it is added, and
   only if no payee with the same name (ignoring case) exists. Rules skipped as
   duplicates never create payees, so the file never collects unused ones.
2. **Categories:** matched by full path (`Food > Groceries`). Missing ones are
   created, parents first. Files from `align_temp_category_rules.py` contain no
   categories, so normally nothing is added here.
3. **Rules:** de-duplicated as described above, then given new keys and
   positions after your existing rules.
4. **Validation:** the whole file is checked against the v1.5 rules. If any
   check fails, **nothing is written** and the errors are listed.
5. **Write:** `FinancialRecord.xhb.bak` is saved, then the master is rewritten.

## 6. Use it in HomeBank

1. Open `FinancialRecord.xhb`.
2. **File > Import** the export, either the original or the `_redacted` one.
3. Rules apply automatically on import. To apply them again later, use
   **Transactions > Auto. Assignments**.

HomeBank only fills in payee and category when **both are empty** on a
transaction. Rules set the payee as well as the category, but only on
transactions they categorize. Older transactions that already have a category
keep an empty payee unless you clear the category and run the rules again.

## Categorizing transactions already in HomeBank

The scripts never import transactions themselves; HomeBank does that. So
transactions imported before their rules existed stay uncategorized. To clean
them up, use your HomeBank file as the source:

```bash
# 1. Rules for every uncategorized memo the mapping table knows.
#    --skip-unmapped lists the unknown memos but still writes rules for the rest.
python3 align_temp_category_rules.py --source FinancialRecord.xhb --skip-unmapped

# 2. Add mappings for the unknown memos that recur (see merchant-mappings.md),
#    re-run step 1, then merge as usual.
python3 merge_new_category_rules_into_master.py --dry-run --verbose
python3 merge_new_category_rules_into_master.py

# 3. One-offs with unique memos (e-transfers, bill payments): set them directly.
python3 set_transaction_category.py --contains "INTERAC ETRNSFR" \
    --category "Hobbies/Leisure > Sports Leagues" --dry-run
python3 set_transaction_category.py --contains "INTERAC ETRNSFR" \
    --category "Hobbies/Leisure > Sports Leagues"
```

4. Open the file in HomeBank and run **Auto. Assignments**. It fills in the
   payee and category on every transaction whose payee and category are both
   still empty.

How the xhb source works:

- It reads the memo (`wording`) of transactions with **no category**.
- It skips transfers between your own accounts, because they don't need a
  category.

How `set_transaction_category.py` works:

- `--contains` can be repeated, and every value must appear in the memo.
- `--date YYYY-MM-DD` narrows the match to a single day.
- `--category` takes a key (`113`) or a full path (`Hobbies/Leisure > Sports Leagues`).
- It only changes uncategorized transactions unless you pass
  `--include-categorized`.
- It saves `FinancialRecord.xhb.pre-categorize.bak` before writing.

## Undoing a merge

```bash
cp FinancialRecord.xhb.bak FinancialRecord.xhb
```
