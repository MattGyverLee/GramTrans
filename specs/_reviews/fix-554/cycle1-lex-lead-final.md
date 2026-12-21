# Issue #554 — MoAlloAdhocProhib FirstAllomorphRA GUID read — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 without an open PR:** none (#22 epic; #305 human-only; #318/#307 on open **#343**).
- **Chosen:** **#554** (P2, **#138** / **#132** never-silent slice) — outer `except pass` on `MoAlloAdhocProhib` `FirstAllomorphRA` wiring swallowed `ICmObject` GUID read failures when `context._dropped` was unwired but `context._exec_skips` was wired. Sibling pattern to compound **#552**; **#418** already dual-sinks inner resolve/wire helpers.

## Diagnosis

After **#418**, `_try_wire_adhoc_first_ra` and `_report_adhoc_unresolved_member` reach `exec_skips` via `_report_adhoc_drop`. The whole `FirstAllomorphRA` block remained inside `try/except (AttributeError, TypeError): pass`, so a populated head allomorph whose GUID could not be read produced no drop row and no `Skip`.

## Resolution

- Unwrap the block: read `FirstAllomorphRA`; on GUID read failure report through `_report_adhoc_drop` with `ctx=context`; only resolve/wire on successful GUID read (`else` branch).

No behavior change when the GUID reads cleanly and wiring succeeds.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue554_adhoc_first_allo_guid_exec_skips.py \
  tests/unit/test_issue418_adhoc_exec_skips.py \
  tests/unit/test_issue132_adhoc_first_ra_add.py -q
```

**Verdict: GO** — refs **#554** / **#138**.