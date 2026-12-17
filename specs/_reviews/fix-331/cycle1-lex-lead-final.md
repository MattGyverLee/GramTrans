# Issue #331 — entry-closure create failures — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bugs without an open PR:** none actionable (#22 epic; #305/#312 ready-for-human; #318/#307 covered by open PR #343 sign-off). **P2/P3 without a dedicated in-flight PR:** **#331** (never-silent entry-closure creates; prior PR #336 not merged onto current `main`).
- **Chosen:** **#331** (bug, needs-triage) — failed **sense** or **allomorph** create in `_walk_lex_entry_closure` swallowed with no `DroppedItemRecord`.

## Diagnosis

In `categories._walk_lex_entry_closure`, the top-level sense loop used `except Exception: continue` around `ILexSenseFactory.Create`, so a failed sense and its owned subtree vanished with no report. In `_walk_entry_allomorphs._mk`, `create_with_guid` failures used `except Exception: return` and a bare `if new_allo is None: return`, so lexeme forms and alternates could fail the same way while Preview still counted them.

## Resolution

- Add `_report_dropped_sense_create_failure` and `_report_dropped_allomorph_create_failure` (FR-010 shape: entry owner, `SensesOS` / `LexemeFormOA` / `AlternateFormsOS`, source item GUID, exception or None reason).
- Wire both create sites to report then continue/skip the failed item only.

No change when create succeeds.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue331_closure_create_failures.py -q
```

**Verdict: GO** — closes #331.