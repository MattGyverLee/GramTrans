# Issue #307 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 without an open PR:** #318 fix merged on `main` (PR #334) but issue still open; #22/#305 are epic or human-only.
- **Chosen (P2, ready-for-agent):** **#307** — `MsEnvFeaturesOA` Move/Preview disagree; failed create/assign returned without a drop record.

## Diagnosis

`_reproduce_msenv_features_oa` could leave Preview showing LINK while Move failed structure create/assign with no `DroppedItemRecord`. Preview skipped the shared factory guard Move used after partial flexicon sync (#317).

## Resolution (on `main`)

- Shared `_msenv_feature_factories` for Move and Preview (#307).
- Broad `except Exception` around structure create/assign and per-spec writes with field- or spec-level `DroppedItemRecord`.
- Unit tests in `tests/unit/test_issue307_msenv_features_write_failures.py` assert Preview/Move parity on factory loss and write failures.

Merged via commits `946abda` / `6f884bb`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue307_msenv_features_write_failures.py -q
```

**NOT live-verified** (host-free unit tests only).

**Verdict: GO** — closes #307.
