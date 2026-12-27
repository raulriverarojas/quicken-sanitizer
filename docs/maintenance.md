# Maintenance

## HomeBank won't open the file

This usually happens after hand-editing, or after an older tool wrote rules
with `searchtext`/`field` attributes, or put `<pay>` before `<asg>`. HomeBank
v1.5 rejects both.

```bash
python3 fix_homebank_xhb.py FinancialRecord.xhb --dry-run   # report only
python3 fix_homebank_xhb.py FinancialRecord.xhb             # repair
```

The repair:

- converts each `<asg>` to `key / flags / pos / name=<pattern> / amount="0"`
  (`patt="1"` becomes `flags="260"`)
- reorders the sections so `<pay>` sits between `<asg>` and `<ope>`
- validates the result, and saves `FinancialRecord.xhb.pre-fix.bak` before
  writing

`merge_new_category_rules_into_master.py --repair` does the same thing. Its
backup is named `.bak` instead.

If validation still fails, for example with `unknown category=…` or a
`duplicate … key`, the problem is a broken reference. Fix it by hand or restore
a backup. The script won't guess.

## Unused categories

```bash
python3 find_redundant_categories.py                          # categories no transaction uses
python3 find_redundant_categories.py --include-assignments    # also count rules as "using" a category
python3 find_redundant_categories.py --include-assignments --purge cleaned.xhb
```

- A category counts as used if any transaction uses it **or any of its
  subcategories**.
- `--purge OUTPUT` writes a **copy** without the unused `<cat>` elements. The
  original is never changed.
- Without `--include-assignments`, a purge can delete categories that rules
  still point at, which leaves the file invalid. Use the flag whenever you
  purge, and run `fix_homebank_xhb.py --dry-run` on the output before you
  replace your master with it.
- The purged copy is written with the standard XML serializer, so formatting
  changes. Run `fix_homebank_xhb.py` on it to restore the usual layout.
- `-q` prints only the list of category lines.
