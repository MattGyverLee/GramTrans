# Issue #865 — UNOWNED_THEN_ADD read-back — lex-lead cycle 1 (final)

**Verdict: GO**

## Scope

`owned._create_owned_child` UNOWNED_THEN_ADD branch (PronunciationsOS, EtymologyOS, ExtendedNoteOS, extended-note ExamplesOS) read-backs owning-collection membership after `Add`. Silent no-ops surface as `create failed` `DroppedItemRecord`s via `_copy_one_owned_child` — parity with #132 / #851 collection writes.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue865_owned_unowned_then_add_readback.py \
  tests/unit/test_owned_object_walk.py -q
```