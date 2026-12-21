# Issue #482 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs without an open PR (**#22** epic, **#305** human-only, **#318**/**#307** on open **#343**). Filed **#482** (P2, **#138** never-silent slice) — Preview **`plan_morph_bundles`** unresolved-ref records and **`plan_analyses`** approve→needs-review verdict records only called `dropped.append`, so harnesses with wired `context._exec_skips` and `dropped=None` lost those gaps from `RunReport.extra_skips` while analyses still planned and Move ran (sibling to open **#468**–**#480** wordforms sinks).

## Diagnosis

FR-016 requires every unresolved morph-bundle reference and needs-review downgrade to be reported at plan time. The FR-010 drop collector is optional in unit harnesses; **#138** mandates a dual sink: `dropped` when wired, else `Skip(DEPENDENCY_UNRESOLVED)` on `context._exec_skips`. Both Preview sites used list-only emission.

## Resolution

- Shared `categories._append_dropped_once_or_exec_skip` (same contract as sibling wordforms PRs).
- `wordforms._report_texts_drop` routes Preview texts-category losses through it (`GrammarCategory.TEXTS`).
- `plan_morph_bundles` unresolved-ref path and `plan_analyses` needs-review downgrade path call `_report_texts_drop` with `ctx`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue482_plan_morph_exec_skips.py \
  tests/unit/test_morph_bundle_wiring.py -q
```

**Verdict: GO** — refs #482, #138.