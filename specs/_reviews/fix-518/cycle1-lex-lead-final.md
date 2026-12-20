# Issue #518 — wordforms plan FR-020 WS capture — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 without an open PR:** none (#22 epic; #305 ready-for-human; #318 / #307 on open **#343**).
- **Chosen:** newly filed **#518** (P2 **#138** never-silent slice). **#516** / PR **#517** wired plan-time text scalar reads and segment `capture_per_ws` with `ctx`; wordforms plan callers still omitted `ctx`, so analysis/gloss/morph **Form** FR-020 drops vanished when `dropped=None` and `context._exec_skips` was wired.

## Diagnosis

`texts.capture_per_ws` routes unmappable WS slots through `categories._append_dropped_once_or_exec_skip` only when `ctx` is passed (#500 on the stacked text chain). `plan_analyses`, `plan_glosses`, and `plan_morph_bundles` called `capture_per_ws(..., dropped=dropped)` without `ctx=ctx`, so `texts.plan_texts` → `_walk_paragraphs` → `plan_analyses` could lose wordform-form WS mapping gaps from `RunReport.extra_skips` even though segment translation capture on the same stack was fixed.

## Resolution

- Thread `ctx=ctx` into all three plan-time `capture_per_ws` invocations in `Lib/wordforms.py`.
- No semantic change when `dropped` is wired or when every WS slot maps.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue518_wordforms_plan_ws_exec_skips.py -q
```

**Verdict: GO** — refs **#518**, **#138**, stacked on **#516** / PR **#517**.