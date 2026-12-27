# Issue #784 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 human-scale).
- **Open labeled P2 bug without PR:** **#319** / **#456** `ready-for-human`; all **#138** throwaway slices on open PRs except this follow-up to **#753**.
- **Filed and fixed:** **#784** (P2, **#138**) — `_complete_reference_form_structs` gated on `if dropped is not None`, so throwaway `dropped=[]` hid fill failures when only `context._exec_skips` was wired.

## Diagnosis

Open **#753** closes the `dropped is None` hole; throwaway closure/harness lists (`dropped=[]`) still short-circuited before `exec_skips`.

## Resolution

- `_report_reference_form_struct_failure` with sink precedence: `context._dropped` → `context._exec_skips` → local `dropped`.
- `execute()` passes `context=exec_ctx` into `_complete_reference_form_structs`.
- Unit tests pin unwired collector, throwaway list, and wired `_dropped` precedence.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue784_reference_forms_throwaway_exec_skips.py \
  tests/unit/test_issue137_reference_forms_featstruc.py -q
```

**Verdict: GO** — closes **#784**; refs **#138**, **#753**, **#137**.