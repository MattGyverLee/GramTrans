# Issue #325 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

Open **P0/P1** bugs without a dedicated open PR: **#318** is fixed on `main` (merged **#334**; issue still open). **#307** is fixed on `main` (commits `946abda` / `6f884bb`; issue still open). Other open bugs (**#331**, **#335**, **#319**–**#326**, **#332**) already have open PRs.

Selected **#325** (sibling of **#316**; no P-label yet): `_apply_child_refs` still swallowed `(AttributeError, TypeError)` from `apply_reference` after reporting `RuntimeError`, and left other exception types unrecorded.

## Diagnosis

In `owned._apply_child_refs`, owned-child reference fields use the same `decide_reference` / `apply_reference` path as top-level entry fields. `UnmappedItemClassError` and `RuntimeError` already produced `DroppedItemRecord`s, but `(AttributeError, TypeError)` used a bare `continue`, and non-`RuntimeError` failures (typical pythonnet / LCM interop) fell through the same hole. The reference binding was lost with no run-report line (Principle I violation; same class as **#316** legs in `categories._call_apply_reference`).

## Resolution

- Replace the split `RuntimeError` + `(AttributeError, TypeError)` handlers with one broad `except Exception` that logs and appends a `DroppedItemRecord` (`apply_reference failed: <type>: <msg>`), matching the never-silent posture of `_call_apply_reference`.
- Unit tests: `TypeError` and a CLR-style stand-in exception both assert exactly one drop on the expected field.

## Verification

- `tests/unit/test_issue325_apply_child_refs.py` (new)

**Verdict: GO** — closes **#325**.