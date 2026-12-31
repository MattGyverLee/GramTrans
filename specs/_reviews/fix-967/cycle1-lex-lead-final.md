# Issue #967 — lex-lead cycle 1 (final)

**Verdict: GO**

## Issue selection (lex-lead)

- **Open P0/P1 bugs without an open PR:** none (#947–#965 have open PRs).
- **Open labeled bugs:** #319 / #456 `ready-for-human` (ineligible).
- **Chosen:** **#967** (P2, `#15` / `#965` sibling): `compute_ref_repoints` omitted affix allomorphs when live `ClassName` was unreadable on `src_form`.

## Diagnosis

`getattr(src_form, "ClassName", None) != "MoAffixAllomorph"` treated unreadable live `ClassName` as non-affix and `continue`d, so LINK stale-ref re-point never considered those allomorphs.

## Resolution

- Added `_is_mo_affix_allomorph_form` (`_class_name_of` + `IMoAffixAllomorph` cast fallback).
- Wired into `compute_ref_repoints` affix filter.
- Unit tests in `tests/unit/test_issue967_ref_repoint_allomorph_classname_read.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue967_ref_repoint_allomorph_classname_read.py \
  tests/unit/test_issue15_ref_repoint.py -q
```

**Refs:** #967, #15.