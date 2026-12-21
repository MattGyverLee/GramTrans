# Issue #319 — lex-lead cycle 1 (final)

## Diagnosis

Open P0/P1 bugs without an open PR: none (#22 epic and #305 are ready-for-human; #318/#307 are on open PR #343). Selected **#319** (P2, needs-triage, child of #135) — multiparagraph custom-field **values** still dropped after #306 value-transfer work; PR #341 only fixes `AddCustomField` destination class for definitions.

`Lib/custom_values.py` routed OwningAtomic (type 23) through `_unsupported_has_value`, which reported a drop ("values of type … are not supported") but never copied the owned `StText` body — so linguists saw attributed loss with no arrival.

## Resolution

- Route `_OWNING_ATOMIC` to `_owning_st_text`: detect `StText`, read ordered paragraph bodies, ensure/create target `StText` on Move, copy paragraphs with WS localization on live hosts, host-free fake path uses `.paragraphs` lists for unit tests.
- Non-`StText` owning atomics keep the existing explicit drop.

## Verification

- `tests/unit/test_issue319_sttext_custom_values.py` (copy, Preview plan count, non-StText drop)
- `tests/unit/test_issue306_custom_values.py` (regression)

**Verdict: GO** — refs #319 (multiparagraph value copy; definition dest-class remains PR #341).