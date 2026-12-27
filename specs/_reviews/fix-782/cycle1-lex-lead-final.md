# Issue #782 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 human-scale; **#138** train **#715–#781** on open PRs).
- **Open labeled P2 bug without PR:** **#319** / **#456** `ready-for-human`; **#780** on open **#781**.
- **Filed and fixed:** **#782** (P2, **#138** never-silent) — closed **#400** routed unfilled created-POS collection losses through `if dropped is not None` only, so throwaway `dropped=[]` hid failures when `context._exec_skips` was wired.

## Diagnosis

`_record_unfilled_pos_collections` matched the pre-**#757** UPDATE helpers: a non-`None` local `dropped` list (including `[]`) short-circuited before `exec_skips`. Host-free harnesses validating via `RunReport.extra_skips` therefore missed created-POS collection fill failures.

## Resolution

- Sink precedence: `context._dropped` → `exec_skips` → local `dropped`.
- Thread optional `context=` from `execute()` / `_fill_created_pos_collections`.
- Unit tests pin throwaway-list + exec_skips and wired `_dropped` precedence.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue782_unfilled_pos_throwaway_exec_skips.py \
  tests/unit/test_issue400_unfilled_pos_exec_skips.py -q
```

**Verdict: GO** — closes **#782**; refs **#138**, **#400**, **#107**.