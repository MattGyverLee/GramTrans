# Issue #448 — lex-lead cycle 1 (final)

## Issue selection

No open P0/P1 bug without an in-flight PR on this cron tick (#318/#307 on #343; #22 epic; #305 human-only). Selected **#448** (P2): `owned._apply_child_refs` and cyclic owned-walk drops silent when `context._dropped` is absent but `context._exec_skips` is wired — next slice of **#138** after **#446**.

## Diagnosis

- `_apply_child_refs` recorded failures only via closure-local `dropped`.
- `categories._add_resolved_to_reference_collection` (called from owned for collection fields) had the same sink.
- Cyclic guard in `walk_owned_children` used `_append_dropped` only.

## Resolution

- `owned._report_owned_child_ref_drop`: prefer `context._dropped`, else `exec_skips`, else local list (#446 shape).
- Routed `apply_reference` exception paths and cyclic owned reports through it.
- `categories._report_ref_collection_add_drop` + `context=` kwarg on `_add_resolved_to_reference_collection`; owned passes `ctx`.

## Verification

- Host-free tests in `tests/unit/test_issue448_apply_child_refs_exec_skips.py` (apply failure, Add failure, cyclic routing).
- Existing #325 / #132 tests unchanged when `dropped` list is wired.

## Verdict

**GO** — bounded never-silent sink; no Preview/Move semantic change when `context._dropped` is wired.