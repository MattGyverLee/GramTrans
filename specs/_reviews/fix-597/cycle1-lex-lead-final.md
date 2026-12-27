# Fix #597 — lex-lead cycle 1 (final)

**Verdict: GO**

## Scope

`slots_execute_action` Carrier B dual sink (`_dropped` / `context._exec_skips`), matching **#571** / **#589** phonology and affix-template precedent. No behavior change when neither collector is wired.

## Risk

Low — localized helper + try/except around existing `apply_carrier_b` call; host-free unit tests pin both sinks.

## QC

- Tests: `tests/unit/test_issue597_slot_carrier_exec_skips.py` (2 cases).
- No FLEx write required for observability-only reporting path.