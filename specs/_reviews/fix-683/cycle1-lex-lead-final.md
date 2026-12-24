# Issue #683 — semantic_domains Create exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train through **#681** on open **#682**).
- **Filed and fixed:** **#683** (P2, **#138**) — `semantic_domains_execute_action` re-raised `ICmSemanticDomainFactory.Create(Guid)` failures; sibling of **#655** (missing source, open PR chain) and **#679**/**#681** (entry-type create sinks, open PR chain).

## Diagnosis

A failed semantic-domain create aborted via `RuntimeError` into `transfer.execute`'s swallowed-exception path. Exec-skips-only harnesses recorded `LeafExecutionFailure` but no category `Skip` on `SEMANTIC_DOMAINS`.

## Resolution

- On `Create` or `_safe_add_to_owner` failure: optional `DroppedItemRecord` when `_dropped` is wired; `Skip(DEPENDENCY_UNRESOLVED)` when `_exec_skips` is wired; `ActionOutcome.skipped(..., recorded=True)` when either sink is wired.
- Do not run multistring copy or `apply_carrier_b` after a failed create.
- When neither sink is wired, preserve fail-loud re-raise (#48 error-text contract).

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue683_semantic_domains_create_exec_skips.py tests/unit/test_issue48_create_guid_errors.py tests/unit/test_issue131_semdomain_create_text.py -q
```

**Verdict: GO** — closes **#683**; refs **#138**, **#655**.