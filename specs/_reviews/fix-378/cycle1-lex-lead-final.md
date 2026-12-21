# Issue #378 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs lack a dedicated open PR on unfixed `main` (#22 epic; #305 human-only; #318/#307 on open **#343**; never-silent entry/reversal batches on open **#360**–**#377**). Filed and fixed new **P2** **#378** — **#138** dropped-record sink for lexical-relation enumeration.

## Diagnosis

`categories._iter_relations_touching_copy_set` already built a `DroppedItemRecord` when `MembersOC` was unreadable on a base-typed `LexRefType` (T123), but passed `dropped if dropped is not None else []` into `_append_dropped_once`. Callers with `dropped=None` lost the report entirely while relations were still not enumerated — the same Preview-vs-Move visibility gap **#138** documents for other writers.

## Resolution

- Extract `_report_lex_ref_type_members_unreadable`: emit the existing drop when `dropped` is wired; otherwise append one `Skip(DEPENDENCY_UNRESOLVED)` on `context._exec_skips` (STEMS category, type GUID).
- Thread `context` through `reproduce_all_lexical_relations` / `plan_all_lexical_relations` call sites.

## Verification

- `tests/unit/test_issue378_lexrel_membersoc_drop_sink.py` (new)
- `tests/unit/test_038_t123_lexrel_base_typed_proxy.py` (regression)

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue378_lexrel_membersoc_drop_sink.py \
  tests/unit/test_038_t123_lexrel_base_typed_proxy.py -q
```

**Verdict: GO** — closes #378 (host-free unit tests only; not live-verified).