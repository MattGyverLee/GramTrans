# fix-422 LexReference TargetsRS exec_skips sink — lex-lead cycle 1 (final)

## Diagnosis

**Issue selection:** No open **P0/P1** bugs lack a dedicated open PR with unfixed code on `main` (#318/#307 on open **#343**; **#22** epic; **#305** human-only). Filed and fixed new **P2** **#422** — **#138** / **#132** never-silent slice for `LexReference.TargetsRS` wiring.

`_try_add_lex_rel_targets_rs_member` and `_rebuild_targets_rs_in_source_order` appended `DroppedItemRecord`s only when the `dropped` list was wired. Callers that attach `context._exec_skips` but omit the per-run drop collector lost those rows on `RunReport.extra_skips` — the same visibility gap **#378** closes for LexRefType `MembersOC`.

## Resolution

- `_report_lex_rel_drop` — drop list when wired, else `Skip(DEPENDENCY_UNRESOLVED)` on `ctx._exec_skips` with `GrammarCategory.STEMS` (aligned with **#378**).
- Route TargetsRS `.Add` and rebuild failures through it; thread `ctx` from `reproduce_lexical_relation`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue422_lexrel_targets_exec_skips.py \
  tests/unit/test_issue132_lexrel_targets_rs_add.py -q
```

**Verdict: GO** — closes **#422** / **#138** (host-free unit tests only; not live-verified).