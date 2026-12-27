# Issue #585 — phonological_rules Carrier B exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22 epic, #305 human-only).
- **Open P2 bugs without PR:** #456 (FlexToolsMCP infra), #319 (human-scale multiparagraph). Phonology exec_skips train **#577**–**#583** already on open PRs.
- **Filed and fixed:** **#585** (P2, **#138** never-silent) — `_phon_rule_apply_body` swallowed `apply_carrier_b` on all three exit paths when only `context._exec_skips` was wired. Sibling to **#573** flat sync (**#574** merged).

## Diagnosis

After GUID-preserving create, Carrier B used bare `except Exception: pass` on early-return subclasses, cast-failure shells, and the main path terminus — same defect class as **#571** / **#575**.

## Resolution

- Route Carrier B failures through existing `_report_phon_rule_flat_drop` with `field_name="ImportResidue"` (dual sink unchanged).

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue585_phonrules_carrier_exec_skips.py tests/unit/test_issue573_phonrules_sync_exec_skips.py -q
```

**Verdict: GO** — closes **#585**; refs **#138**, **#573**, **#571**.