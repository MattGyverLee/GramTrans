# Issue #546 — compound owned MSA PartOfSpeechRA unresolved — lex-lead cycle 1 (final)

## Issue selection

No open **P0** bugs. Open **P1** without a dedicated open PR: **#22** (conflict-mode epic), **#305** (human-scale WS), **#318** (on open **#343**). Selected newly filed **#546** (P2, `#138` never-silent slice on the compound T010 stack after **#542**/**#544**).

## Diagnosis

`_wire_compound_msas` creates owned `IMoStemMsa` children and assigns `PartOfSpeechRA` only when `_resolve_pos` finds the source POS GUID in the target. When the source names a POS that never transferred, Move leaves the owned MSA with a null `PartOfSpeechRA` and reports nothing — harnesses that wire `context._exec_skips` but omit `context._dropped` lose the gap from `RunReport.extra_skips`, same contract **#542**/**#544** close for create failures and `LinkerOA`.

## Resolution

- After a successful owned-MSA create, when the source carried a non-null `PartOfSpeechRA` but resolution returned `None`, call `_report_adhoc_drop` with `field_name="{slot}.PartOfSpeechRA"` (dual sink via **#418** helper).

## Verification

- `tests/unit/test_issue546_compound_msa_pos_exec_skips.py`

**Verdict: GO** — refs #546.