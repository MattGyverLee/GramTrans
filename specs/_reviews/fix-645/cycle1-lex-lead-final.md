# Issue #645 — phonological rules source object exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train **#577–#643** on open **#578–#644**).
- **Filed and fixed:** **#645** (P2, **#138** / T033) — `phonological_rules_execute_action` skipped when the source rule is absent without appending to `context._exec_skips`, sibling of **#643** (open **#644**) and **#573** / **#585** (sync/Carrier B).

## Diagnosis

The source scan failure path returned `ActionOutcome.skipped` with default `recorded=False` only. Exec-skips-only harnesses saw no `Skip` on `PHONOLOGICAL_RULES` for stale planned GUIDs.

## Resolution

- Source rule lookup runs before LCM imports so host-free unit tests can exercise the missing-GUID path without pythonnet.
- On missing source rule, append one `Skip(DEPENDENCY_UNRESOLVED)` on `GrammarCategory.PHONOLOGICAL_RULES` with detail `source phonological rule … not found in the source project`.
- Set `recorded=True` on the skipped outcome when `_exec_skips` is wired.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue645_phon_rules_source_exec_skips.py -q
```

**Verdict: GO** — closes **#645**; refs **#138**, **#643**.