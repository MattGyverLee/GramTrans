# Issue #311 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs lack a dedicated open PR (**#318**/**#307** → **#343**; **#346** → **#347**; **#344** → **#345**; **#310** → **#348**; **#305**/**#22** human-only). Selected **P2** **#311** (`ready-for-agent`, no in-flight PR).

## Diagnosis

`StStyle` objects include stock sheet entries plus user-created names. GramTrans had no create path and no reporting, so custom styles and rich-text runs referencing them could diverge silently from operator expectations. Flexicon exposes enumeration via `LangProject.StylesOC` but no reviewed `ApplySyncableProperties` / factory surface for style creation (create path deferred).

## Resolution (phase 1)

- New `Lib/styles.py`: baseline target style names; one `DroppedItemRecord` per source style name absent from that baseline (`user-created style not transferred (#311)`).
- Preview/Move parity: `report_missing_user_styles` from `preview.build_run_plan` and `transfer.execute`.
- Rich-text: `report_missing_named_styles_in_tss` on LexEntryRef Summary copy when `ktptNamedStyle` names a style missing on target.
- Unit tests: `tests/unit/test_issue311_user_styles.py`.

Full style reproduce + `in_scope_classes` comparator remain on **#311**.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue311_user_styles.py -q
```

NOT live-verified this run (no FieldWorks host).

## Verdict

**GO** — bounded never-silent phase aligned with **#310** phase 1; does not close **#311**.