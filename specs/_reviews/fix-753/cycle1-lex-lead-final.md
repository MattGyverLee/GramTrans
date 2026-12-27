# Issue #753 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

No open **P0/P1** bug lacked an in-flight PR (#22/#305 human; #751 on open **#752**). Filed and fixed new **P2** **#753** — `_complete_reference_form_structs` reported `#137` fill failures only on an explicit `dropped` list, so exec-skips-only harnesses missed ReferenceFormsOC completion losses (aligned with **#400** on POS collection fill).

## Diagnosis

The post-pass used `if dropped is not None` before `_append_dropped_once`. Host-free harnesses wire only `context._exec_skips`; production `execute()` still passes `_dropped`, so live Move used `extra_dropped_items` — the gap is visibility parity on the never-silent train (**#138**).

## Resolution

- Add `_report_reference_form_struct_failure` with dropped → exec_skips fallback.
- Thread `context=exec_ctx` from `transfer.execute`.
- Unit test pins exec-skips-only path.

## Tests

`PYTHONPATH=src python3 -m pytest tests/unit/test_issue753_reference_forms_exec_skips.py tests/unit/test_issue137_reference_forms_featstruc.py -q`

## Verdict

**GO** — bounded reporting fix; no change when `dropped` is wired.