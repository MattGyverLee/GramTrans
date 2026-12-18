# Issue #344 — lex-lead cycle 1 (final)

## Diagnosis

Open **P0/P1** bugs without a dedicated open PR: none (**#318**/**#307** fixed on `main`, sign-off in open **#343**). **#325** has open **#342**/**#343**. Selected **P2** **#344** (new): after a successful non-atomic `apply_reference` in `owned._apply_child_refs`, a lazy `categories` import failure only logged a warning — the resolved reference was not attached and no `DroppedItemRecord` was emitted, unlike `categories._call_apply_reference` (#42/#132 pattern).

## Resolution

- On `ImportError` from the lazy `categories` import, append a `DroppedItemRecord` identifying the owner field, resolved item, and import failure (never-silent, Principle I).
- Log includes the exception with `exc_info=True`.

## Verification

- `tests/unit/test_issue344_apply_child_refs_import.py::test_apply_child_refs_records_drop_when_categories_import_fails`

**Verdict: GO** — closes #344.