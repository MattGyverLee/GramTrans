# Issue #398 — phon-rule structural rebuild GUID-collision sink — lex-lead cycle 1 (final)

## Diagnosis

Open P0/P1 without an open PR: none (#22 epic, #305 ready-for-human, #318/#307 on open #343).

Selected **#398** (P2, #138 dropped-record sink; #132 never-silent family) —
`_report_guid_collision_blocked` on the UPDATE `structural_rebuild` path when
issue **#47** preflight refuses to mutate a rule tree.

When `dropped` was wired, a `DroppedItemRecord` was emitted. When `dropped` was
absent, the helper returned immediately after `report_sink.Warning` — the refusal
never reached `RunReport.extra_skips`. Same shape as **#388** / **#396**.

## Resolution

- Extend `_report_guid_collision_blocked` to return `Skip(DEPENDENCY_UNRESOLVED)`
  when `dropped` is unwired (optional `category` for the overwrite loop).
- `_execute_phon_rule_structural_update` returns a one-element skip list on
  preflight refusal when no drop record was written.

ADD-path refusal (`RuntimeError` before create) unchanged.

## Verification

- `tests/unit/test_issue398_guid_collision_skip.py` (new)
- Full module `pytest tests/unit/test_issue398_guid_collision_skip.py -q`

**Verdict: GO** — fixes **#398**; refs **#138** / **#132**.