# Issue #319 — lex-lead cycle 2 (final)

## Diagnosis

Value copy and `AddCustomField` destination class landed on `main` (#369, #341/#457). Open acceptance gap: entry-closure Move/Preview harnesses that wire only `context._exec_skips` still passed throwaway `dropped=[]` into `custom_values._report_custom_field_drop`. The reporter treated any non-`None` list as the collector, so multiparagraph transfer failures never reached `RunReport.extra_skips` (same precedence class as #331 / #434 / open #735).

## Resolution

- Restore canonical sink order on `_report_custom_field_drop`: `context._dropped` → `context._exec_skips` → local `dropped`.
- Unit tests for throwaway-list + exec_skips-only wiring and for `context._dropped` precedence.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue319_custom_throwaway_exec_skips.py \
  tests/unit/test_issue319_sttext_custom_values.py \
  tests/unit/test_issue416_custom_exec_skips.py -q
```

**Verdict: GO** — closes #319 (definition + value copy + harness visibility). Live FLEx reopen check remains human (#319 checklist).