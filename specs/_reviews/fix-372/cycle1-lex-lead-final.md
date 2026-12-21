# Issue #372 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 without an open PR:** none actionable (**#22** epic; **#305** ready-for-human; **#318** fix on `main` with reconciliation helper, open umbrella **#343**).
- **Chosen (P2 fallback):** **#372** — `.NET`-shaped `ReversalForm` write silently skipped when `TsStringUtils` import fails (docstring-acknowledged host-free gap; sibling to **#363** duck-typed swallow, which has open **#364**).

## Diagnosis

`_set_reversal_form_alt` selects the live `.NET` branch from the object's shape (`_is_dotnet_object`), not from whether SIL is importable. The lazy `from SIL.LCModel.Core.Text import TsStringUtils` handler used bare `return`, so Move finished with no `DroppedItemRecord` while the alt never landed — the opposite of issue **#46** reporting on the succeeding-import path.

## Resolution

- On `ImportError`: log and append the same `ReversalForm` / WS-id drop row with reason `ReversalForm write failed: ImportError: …`.
- Duck-typed and successful `.NET` paths unchanged.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue372_reversal_form_import_drop.py -q
```

**NOT live-verified** (host-free fakes only).

## Verdict

**GO** — closes #372.