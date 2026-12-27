# Issue #641 — phon_feat_types source object exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train **#577–#639** on open **#578–#640**).
- **Filed and fixed:** **#641** (P2, **#138** / T033) — `phon_feat_types_execute_action` skipped when the source phon struct type is absent without appending to `context._exec_skips`, sibling of **#639** (open **#640**) and **#587** (Carrier B, open **#588**).

## Diagnosis

The source scan failure path returned `ActionOutcome.skipped` with default `recorded=False` only. Exec-skips-only harnesses saw no `Skip` on `PHON_FEAT_TYPES` for stale planned GUIDs.

## Resolution

- On missing source type, append one `Skip(DEPENDENCY_UNRESOLVED)` on `GrammarCategory.PHON_FEAT_TYPES` with detail `source phon feature structure type … not found in the source project`.
- Set `recorded=True` on the skipped outcome when `_exec_skips` is wired.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue641_phon_feat_types_source_exec_skips.py -q
```

**Verdict: GO** — closes **#641**; refs **#138**, **#639**.