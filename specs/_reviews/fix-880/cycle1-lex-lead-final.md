# Issue #880 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

Open P0/P1 bugs without PR: none. Labeled P2 bugs (#319, #456) are `ready-for-human` or infra. #878 follow-up explicitly scoped `custom_values._copy_st_text_paragraphs` Contents read-back out of #878 (PR #879). Self-filed **#880** for that slice.

## Diagnosis

After R6 ratchet (#877), `_copy_st_text_paragraphs` verified `ParagraphsOS.Add` but still assigned `IStTxtPara.Contents` without read-back. A silent setter no-op left owned empty paragraphs while `landed = True`, so multiparagraph custom-field copy could look successful until field-level verify — same class as #878 / #873.

## Resolution

Wrap each `Contents` write in `verified_write` with `_tss_read_text` read-back; on failure emit `WRITE_FAILED` via the existing `drop` callback and continue remaining paragraphs.

## Verification

- `tests/unit/test_issue880_custom_values_contents_readback.py` (new)
- `tests/unit/test_issue319_sttext_custom_values.py` (regression)

**Verdict: GO**