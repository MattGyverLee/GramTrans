# Issue #639 — feature_struct_types source object exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train **#577–#637** on open **#578–#638**).
- **Filed and fixed:** **#639** (P2, **#138** / T033) — `feature_struct_types_execute_action` skipped when the source struct type is absent without appending to `context._exec_skips`, sibling of **#637** (open **#638**) and **#587** (Carrier B, open **#588**).

## Diagnosis

The source scan failure path returned `ActionOutcome.skipped` with default `recorded=False` only. Exec-skips-only harnesses saw no `Skip` on `FEATURE_STRUCT_TYPES` for stale planned GUIDs.

## Resolution

- On missing source type, append one `Skip(DEPENDENCY_UNRESOLVED)` on `GrammarCategory.FEATURE_STRUCT_TYPES` with detail `source feature structure type … not found in the source project`.
- Set `recorded=True` on the skipped outcome when `_exec_skips` is wired.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue639_feature_struct_types_source_exec_skips.py -q
```

**Verdict: GO** — closes **#639**; refs **#138**, **#637**.