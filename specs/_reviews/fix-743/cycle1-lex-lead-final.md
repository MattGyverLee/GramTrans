# Issue #743 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bugs without an open PR:** none actionable (**#305** / **#22** ready-for-human).
- **Open P2 bugs without PR:** **#319** already fixed on `main` (PR #369); filed **#743** as the next **#138** never-silent slice.

## Diagnosis

**#404** routed picture drops to `context._exec_skips` when `dropped is None`. Closure walks that pass throwaway `dropped=[]` still satisfied `if dropped is not None` first, so harness-only `exec_skips` wiring missed picture losses (parallel to **#741** / **#735**).

## Resolution

- `pictures._append_dropped`: sink precedence `context._dropped` → `context._exec_skips` → local `dropped`.
- Unit tests for throwaway-list + `context._dropped` preference.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue743_picture_throwaway_exec_skips.py \
  tests/unit/test_issue404_picture_exec_skips.py -q
```

**NOT live-verified** (host-free unit tests only).

**Verdict: GO** — refs **#743**, **#138**, **#404**.