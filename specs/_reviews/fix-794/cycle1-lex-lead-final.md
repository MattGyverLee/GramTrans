# Issue #794 — stratum drain miss reporting — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none.
- **Open labeled P2 bugs without PR:** only **#456** (FlexToolsMCP cloud; out of repo scope).
- **Filed and fixed:** **#794** (P2, **#138** never-silent) — `_drain_phon_rule_stratum_wiring` print-only paths when deferred rule or stratum GUIDs fail to resolve after STRATA.

## Diagnosis

Deferred stratum wiring enqueue (**#132**) drains after STRATA. setattr/read-back failures are reported; resolution misses (`rule` absent from `PhonRulesOS`, stratum GUID absent from `target.Strata`) only printed `[WARN]` with no `DroppedItemRecord` / `Skip`.

## Resolution

- Add `_report_phon_rule_stratum_drain_failure` with canonical precedence: `context._dropped` → `context._exec_skips` → drain-local `dropped`.
- Route both drain miss branches through it (one report per affected deferred slot).

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue794_phon_rule_stratum_drain_miss.py \
  tests/unit/test_issue132_phon_rule_stratum_ra.py -q
```

**Verdict: GO** — closes **#794**; refs **#138**, **#132**; complements **#792** (stratum RA setattr sink).