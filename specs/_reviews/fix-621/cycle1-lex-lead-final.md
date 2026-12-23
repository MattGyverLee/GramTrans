# Issue #621 — pos_inflectable_feats malformed compound exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train **#577–#619** on open **#578–#620**).
- **Filed and fixed:** **#621** (P2, **#138** / T033) — `pos_inflectable_feats_execute_action` skipped on malformed `pos::feat` compound `source_guid` without appending to `context._exec_skips`, unlike **#619** binding miss (open **#620**) and unresolved owner POS on sibling POS-owned reference wirers.

## Diagnosis

The early guard for `"::" not in src_compound` returned `ActionOutcome.skipped` with default `recorded=False` only. Exec-skips-only harnesses saw no `Skip` on `POS_INFLECTABLE_FEATS` for corrupt planned keys.

## Resolution

- On malformed compound key, append one `Skip(DEPENDENCY_UNRESOLVED)` on `GrammarCategory.POS_INFLECTABLE_FEATS` with the bad `source_guid`.
- Set `recorded=True` on the skipped outcome when `_exec_skips` is wired.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue621_pos_inflfeats_malformed_exec_skips.py \
  tests/unit/test_categories_pos_inflectable_feats.py::test_execute_action_malformed_compound_guid_returns_none -q
```

**Verdict: GO** — closes **#621**; refs **#138**, **#619**.