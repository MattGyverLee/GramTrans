# Issue #796 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bugs without an open PR:** none actionable (#22/#305 human-only scope).
- **Open labeled P2 bugs without PR:** #319/#456 covered or out-of-repo; #792/#794 in flight on stratum wiring.
- **Chosen:** **#796** (P2, `#138` never-silent slice): `_phon_rule_apply_body` Disabled copy failures were print-only when `dropped` was unwired.

## Diagnosis

`Disabled` is copied outside flexicon sync. `(AttributeError, TypeError)` on assignment logged `[WARN]` to stderr only, so exec-skips-only harness runs had no RunReport line when LCM rejected the write.

## Resolution

- Route failures through existing `_report_phon_rule_flat_drop` with `field_name="Disabled"`.
- Unit tests mirror **#573** (`test_issue796_phonrules_disabled_exec_skips.py`).

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue796_phonrules_disabled_exec_skips.py -q
```

**Verdict: GO** — refs **#796**, **#138**.