# Issue #579 — strata exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 human-scale; **#577** has open PR **#578**).
- **Filed and fixed:** **#579** (P2, **#138** never-silent) — `strata_execute_action` swallowed `Strata` sync failures (`except (AttributeError, TypeError): pass`) and Carrier B errors with no `context._exec_skips` routing. Sibling to **#575** / **#577**.

## Diagnosis

After GUID-preserving create, property sync failures left hollow strata with no run-report line when only `_exec_skips` was wired. Carrier B used bare `except Exception: pass` (same defect class as **#571** / **#575**).

## Resolution

- Add `_report_strata_drop` dual sink (`GrammarCategory.STRATA`, owner `MoStratum`).
- On sync failure, log warning and report `field_name="SyncableProperties"`.
- On `apply_carrier_b` raise, report `field_name="ImportResidue"`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue579_strata_exec_skips.py -q
```

**Verdict: GO** — closes **#579**; refs **#138**, **#16**, **#575**, **#577**.