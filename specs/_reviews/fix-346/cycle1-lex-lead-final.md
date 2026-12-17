# Issue #346 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 without an open PR:** none actionable (**#318**/**#307** fixed on `main`, sign-off in open **#343**; **#305**/**#22** ready-for-human).
- **Chosen (P2 fallback):** **#346** — `_create_owner_plus_type_child` logged or swallowed `TypeRA` `apply_reference` failures and only emitted the fallback substitution drop with a misleading reason. (Open **#347** branched with unrelated hunks; this PR is a clean slice from current `main`.)

## Diagnosis

`OwnedCreateKind.OWNER_PLUS_TYPE` resolves `TypeRA` before `ICmTranslationFactory.Create`. `UnmappedItemClassError` was recorded; `RuntimeError` was log-only; `(AttributeError, TypeError)` used `pass`. When `resolved_type` stayed `None`, the lead-decided fallback still created the translation and reported `translation type unresolved; substituted …` with no line naming the binding failure — unlike `_apply_child_refs` after **#325**.

## Resolution

- Replace the split handlers with one `except Exception` arm that logs (error for `RuntimeError`, warning otherwise) and appends `apply_reference failed: {ExcType}: {msg}` on `TypeRA`.
- Fallback substitution unchanged when policy still applies (two drops when both failure and substitution occur).

No change when `apply_reference` succeeds.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue346_owner_plus_type_apply.py -q
```

**NOT live-verified** (host-free unit tests only).

**Verdict: GO** — closes #346, refs #325.