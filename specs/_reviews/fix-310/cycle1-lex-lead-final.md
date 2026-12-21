# Issue #310 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 without an open PR:** none actionable (**#318**/**#307** on open **#343**; **#346** on **#347**; **#344** on **#345**; **#305**/**#22** ready-for-human).
- **Chosen (P2, ready-for-agent):** **#310** — `VirtualOrdering` custom list order is lexical data with no transfer path; loss was silent.

## Diagnosis

`VirtualOrdering` objects (unowned; `Source` + `Field` + ordered `Items`) override subentry / complex-form list order on `LexEntry` and `LexSense`. GramTrans had no write site and no drop reporting, violating Principle I for the 73 corpus instances (Ejagham Mini: 1).

## Resolution (phase 1)

- `Lib/virtual_ordering.py` enumerates source `VirtualOrdering` instances once per run (via `census.objects_in_class`) and indexes by owner GUID.
- `report_dropped_virtual_orderings` emits one `DroppedItemRecord` per ordering (`custom virtual-list order not transferred (#310)`), with `field_name` set to the ordering’s `Field`.
- Wired at Move + Preview parity sites: entry and top-level sense in `categories._walk_lex_entry_closure` / `_plan_entry_reference_decisions`, and subsenses in `owned.walk_owned_children` / `plan_owned_object_decisions`.

Full reproduce + census comparator remain follow-up within **#310**.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue310_virtual_ordering_drop.py -q
```

**NOT live-verified** (host-free unit tests only; FlexToolsMCP unavailable this run).

**Verdict: GO** — partial **#310** (explicit drops); does not close promotion to `in_scope_classes`.