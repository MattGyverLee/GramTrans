# Issue #558 — MoMorphAdhocProhib RestOfMorphsRS member GUID read — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 without an open PR:** none (#22 epic; #305 human-only; #318/#307 on open **#343**).
- **Chosen:** **#558** (P2, **#138** / **#132** never-silent slice) — `RestOfMorphsRS` loop used `_guid_str_from`; empty GUID skipped reporting because `_report_adhoc_unresolved_member` no-ops on falsy `member_guid`. Harnesses with only `context._exec_skips` stayed blind. Symmetric to **#556** (`FirstMorphemeRA` GUID read).

## Diagnosis

After **#556**, the head morpheme slot reports unreadable GUIDs through `_report_adhoc_drop`. Secondary morphemes still relied on `_guid_str_from` returning `""` on failure, which never reached the dual sink.

## Resolution

- Per-member `ICmObject` GUID read in the `RestOfMorphsRS` loop; on failure report through `_report_adhoc_drop` with `ctx=context` and `continue`.
- Remove the outer `try/except` that swallowed enumeration failures for this block (list read remains direct).

No behavior change when member GUIDs read cleanly and wiring succeeds.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue558_morph_adhoc_rest_guid_exec_skips.py \
  tests/unit/test_issue556_morph_adhoc_first_guid_exec_skips.py \
  tests/unit/test_issue554_adhoc_first_allo_guid_exec_skips.py \
  tests/unit/test_issue132_adhoc_rest_rs_add.py -q
```

**Verdict: GO** — refs **#558** / **#138**.