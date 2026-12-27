# Issue #703 — phonemes empty PhonemeSetsOS exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 human-scale; **#138** train through **#701** on open **#702**).
- **Filed and fixed:** **#703** (P2, **#138** never-silent) — `phonemes_execute_action` returned a bare skip when `PhonemeSetsOS` is empty; **#643** (open **#644**) covers missing source only.

## Diagnosis

Phase 3a assumes `PhonemeSetsOS[0]` as owner (`specs/005-phonology-block/spec.md`). When the target list is empty, execute returns `ActionOutcome.skipped` without touching `context._exec_skips`, so fidelity harnesses miss the prerequisite failure (inventory row: PhPhoneme "returns None silently").

## Resolution

- On empty `PhonemeSetsOS`, append `Skip(DEPENDENCY_UNRESOLVED)` when `_exec_skips` is wired; set `ActionOutcome.skipped(..., recorded=True)`.
- Preserve legacy bare skip when no sink is present.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue703_phonemes_empty_phoneme_set_exec_skips.py -q
```

**Verdict: GO** — closes **#703**; refs **#138**, **#643**, **#005**.