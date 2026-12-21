# Issue #386 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs lack a dedicated open PR with unfixed code on `main` (#22 epic; #305 human-only; #318/#307 on open **#343**; never-silent batches on open **#360**–**#385**). Filed and fixed new **P2** **#386** — **#138** dropped-record sink for affix-template create-time slot-sequence `Add` reporting.

## Diagnosis

`_try_add_affix_template_slot_member` (issue **#132**) logged and appended a `DroppedItemRecord` only when `dropped is not None`. Callers that wire `context._exec_skips` but omit the per-run drop collector lost the loss on the Move report — the same visibility gap **#382**/**#384** closed for `ExceptionFeaturesOC` and struct-type `FeaturesRS.Add`.

## Resolution

- Add optional `context` to `_try_add_affix_template_slot_member`.
- When `dropped` is wired: unchanged `DroppedItemRecord` path.
- Otherwise append `Skip(DEPENDENCY_UNRESOLVED)` on `context._exec_skips` (`GrammarCategory.AFFIX_TEMPLATES`, template GUID).
- `affix_templates_execute_action` passes `context` through at the create-time slot wiring call site.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue386_affix_template_slot_drop_sink.py \
  tests/unit/test_issue132_affix_template_slot_add.py -q
```

**Verdict: GO** — closes #386 (host-free unit tests only; not live-verified).