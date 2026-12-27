# Issue #643 — phonemes source object exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train **#577–#641** on open **#578–#642**).
- **Filed and fixed:** **#643** (P2, **#138** / T033) — `phonemes_execute_action` skipped when the source phoneme is absent without appending to `context._exec_skips`, sibling of **#641** (open **#642**) and **#577** (sync/Carrier B).

## Diagnosis

The source scan failure path returned `ActionOutcome.skipped` with default `recorded=False` only. Exec-skips-only harnesses saw no `Skip` on `PHONEMES` for stale planned GUIDs.

## Resolution

- Source phoneme lookup runs before LCM imports so host-free unit tests can exercise the missing-GUID path without pythonnet.
- On missing source phoneme, append one `Skip(DEPENDENCY_UNRESOLVED)` on `GrammarCategory.PHONEMES` with detail `source phoneme … not found in the source project`.
- Set `recorded=True` on the skipped outcome when `_exec_skips` is wired.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue643_phonemes_source_exec_skips.py -q
```

**Verdict: GO** — closes **#643**; refs **#138**, **#641**.