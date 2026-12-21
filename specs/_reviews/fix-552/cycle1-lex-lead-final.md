# Issue #552 — compound LinkerOA GUID read never-silent — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 without a dedicated open PR:** none (#22/#305 epics; #318 on **#343**; #331 on **#520**).
- **Chosen:** newly filed **#552** (P2, `#138` never-silent slice on `_wire_compound_msas` after **#550** / PR **#551**).

## Diagnosis

After **#544**, unresolved or assignment-failed `LinkerOA` links reported through `_report_adhoc_drop`. The linker block remained wrapped in `except (AttributeError, TypeError): pass`, so a populated `LinkerOA` whose `ICmObject(linker).Guid` read failed left harnesses with `context._exec_skips` and no `dropped` blind — same gap **#548** closed for owned-MSA source GUID reads.

## Resolution

- Read `linker_guid` in its own `try/except`; on failure call `_report_adhoc_drop` with `field_name=LinkerOA` and drop the outer swallowing envelope.
- Host-free unit tests in `tests/unit/test_issue552_compound_linker_guid_exec_skips.py` (exec_skips + dropped paths).

No behavior change when GUID read, resolution, and assignment succeed.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue552_compound_linker_guid_exec_skips.py \
  tests/unit/test_issue544_compound_linker_exec_skips.py \
  tests/unit/test_issue550_compound_headlast_exec_skips.py -q
```

**Verdict: GO** — refs #552, #138, #544.