# Issue #841 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs without a PR (**#22** epic; **#305** human-only). Labeled **P2** bugs **#319** / **#456** are `ready-for-human`. **#837** / **#839** have open PRs. Filed and fixed **#841** — sense-list `AppendixesRC` / `ThesaurusItemsRC` silent Add no-op (#132 / #839 sibling).

## Diagnosis

Issue **#132** reported raising `.Add()` failures on the feature **030** sense-list Move path; a non-raising pythonnet/LCM no-op still left the sense collection empty while LINK `ReferenceDecisionRecord` rows looked successful — same never-silent gap **#839** closes on `_add_resolved_to_reference_collection`.

## Resolution

- Add `categories._try_add_sense_list_member` (Add + `_collection_already_has` read-back + `WRITE_FAILED` via `_report_sense_list_add_failure.fail_detail`).
- Route `_resolve_sense_appendixes` and `_resolve_sense_thesaurus_items` Move writes through the helper.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue841_sense_list_add_readback.py \
  tests/unit/test_issue132_sense_list_add_swallow.py \
  tests/unit/test_issue432_sense_list_exec_skips.py -q
```

**NOT live-verified** (host-free unit tests only).

**Verdict: GO** — closes #841; refs #132, #138.