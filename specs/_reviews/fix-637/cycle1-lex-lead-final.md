# Issue #637 — inflection_features source object exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train **#577–#635** on open **#578–#636**).
- **Filed and fixed:** **#637** (P2, **#138** / T033) — `inflection_features_execute_action` skipped when the source feature is absent without appending to `context._exec_skips`, sibling of **#625** (open **#626**) and **#627** (open **#628**).

## Diagnosis

The source scan failure path returned `ActionOutcome.skipped` with default `recorded=False` only. Exec-skips-only harnesses saw no `Skip` on `INFLECTION_FEATURES` for stale planned GUIDs.

## Resolution

- On missing source feature, append one `Skip(DEPENDENCY_UNRESOLVED)` on `GrammarCategory.INFLECTION_FEATURES` with detail `source inflection feature … not found in the source project`.
- Set `recorded=True` on the skipped outcome when `_exec_skips` is wired.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue637_inflection_features_source_exec_skips.py -q
```

**Verdict: GO** — closes **#637**; refs **#138**, **#625**.