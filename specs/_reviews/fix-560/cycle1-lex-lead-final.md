# Issue #560 — MoAlloAdhocProhib RestOfAllosRS member GUID read — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 without an open PR:** none (#22 epic; #305 human-only; #318/#307 on open **#343**).
- **Chosen:** **#560** (P2, **#138** / **#132** never-silent slice) — `RestOfAllosRS` loop lived inside `try/except (AttributeError, TypeError): pass`, so a per-member `ICmObject` GUID read failure vanished when `context._dropped` was unwired but `context._exec_skips` was wired. Symmetric to **#558** (`RestOfMorphsRS`, PR **#559**).

## Diagnosis

After **#418**, inner resolve/wire helpers dual-sink through `_report_adhoc_drop`. The tail-allomorph loop for `MoAlloAdhocProhib` still wrapped the whole enumeration in an outer swallow, so harnesses with only `context._exec_skips` missed unreadable tail members.

## Resolution

- Per-member `ICmObject` GUID read in the `RestOfAllosRS` loop; on failure report through `_report_adhoc_drop` with `ctx=context` and `continue`.
- Remove the outer `except pass` for this block (list read remains direct).

No behavior change when member GUIDs read cleanly and wiring succeeds.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue560_allo_adhoc_rest_guid_exec_skips.py \
  tests/unit/test_issue418_adhoc_exec_skips.py \
  tests/unit/test_issue132_adhoc_rest_rs_add.py -q
```

**Verdict: GO** — refs **#560** / **#138**.