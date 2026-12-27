# Issue #792 — phon-rule stratum RA wire sink — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none.
- **Open P2 bug without PR:** only **#456** (FlexToolsMCP cloud; out of repo scope).
- **Filed and fixed:** **#792** (P2, **#138** never-silent) — `_try_wire_phon_rule_stratum_ra` logged stratum RA failures but only appended `DroppedItemRecord` to a closure-local `dropped` list, with no `context._exec_skips` path. Sibling to **#132** stratum RA reporting and **#741** phon-rule drop reporters.

## Diagnosis

Harness Move paths pass throwaway `dropped=[]` while sinking through `RunReport.extra_skips`. `_phon_rule_apply_body` prefers that list over `context._dropped`, so stratum wire failures never reached `extra_skips`. When `dropped is None` and only `exec_skips` is wired, failures were log-only.

## Resolution

- Add `_report_phon_rule_stratum_wire_drop` with canonical precedence: `context._dropped` → `context._exec_skips` → local `dropped`.
- Route both assignment and read-back failure paths through it; pass `context` from immediate wire and drain call sites.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue792_phon_rule_stratum_throwaway_exec_skips.py \
  tests/unit/test_issue132_phon_rule_stratum_ra.py -q
```

**Verdict: GO** — closes **#792**; refs **#138**, **#132**.