# Issue #450 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug without an in-flight PR (#318/#307 on **#343**; #22 epic; #305 human-only). Filed **P2** **#450** — `owned._create_owner_plus_type_child` type-policy drops silent when `context._dropped` is absent but `context._exec_skips` is wired; next slice of **#138** after **#446** / open **#447**.

## Diagnosis

**#446** routed `_copy_one_owned_child` create/sync failures through a shared sink; `OWNER_PLUS_TYPE` translation-type substitution and skip-creation records still called `_append_dropped(dropped, …)` only, so host-free Move fakes with `exec_skips` alone lost those lines on `RunReport.extra_skips`.

## Resolution

- Added `_report_owned_drop` / `_skip_category_for_owned` (same precedence as **#446**; `CmTranslation` → `GrammarCategory.SENSE`).
- Routed all `_create_owner_plus_type_child` policy drops (including `UnmappedItemClassError`) through `_report_owned_drop`.

## Verification

- `tests/unit/test_issue450_owner_plus_type_exec_skips.py` (substitution, skip-creation, wired local `dropped` regression)

**Verdict: GO** — closes **#450**; refs **#138**.