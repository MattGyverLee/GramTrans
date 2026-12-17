# Issue #363 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 without an open PR:** none actionable (**#22** epic; **#305**/**#318** ready-for-human or covered by open **#343**; **#359**/**#361** have open **#360**/**#362**).
- **Chosen (P2 fallback):** **#363** — duck-typed `ReversalForm.set_String` failures were swallowed after the live-path drop reporting added for **#46**.

## Diagnosis

`_set_reversal_form_alt` branches on object shape. The .NET path already appends `DroppedItemRecord` rows for WS-handle misses and write failures when `dropped` is wired. The LCM-shaped duck-typed branch called `set_String(ws_id, text)` but caught `(AttributeError, TypeError)` with `pass`, so Move could finish “cleanly” while a non-primary reversal-form alt never landed.

## Resolution

- On duck-typed `set_String` failure: log a warning and append the same `ReversalForm write failed: {ExcType}: {msg}` drop shape as the .NET path (field `ReversalForm`, `item_name` = WS id).
- Leave `set_string` success, inert shapes, and the .NET path unchanged.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue363_reversal_form_alt_drop.py -q
```

**NOT live-verified** (host-free fakes only).

## Verdict

**GO** — closes #363.