"""Issue #287 -- Move applies Preview's planned reference decisions.

Preview records `ReferenceDecisionRecord`s on the plan; Move used to ignore
them and re-run `decide_reference`, so the two could disagree (a create
Preview refused could reopen on Move). These tests pin the seam:
`references.decide_or_planned` reconstructs the planned decision when the
run context carries the plan index, and only decides fresh when Preview
made no decision for that (owner, field, item).

Also pins the single-sourcing of the OVERWRITE reference-field sets
(previously duplicated literals in preview.py and transfer.py).
"""
from __future__ import annotations

import types

from gramtrans.Lib import categories, preview, references, transfer
from gramtrans.Lib.models import (
    ReferenceAction,
    ReferenceCardinality,
    ReferenceDecisionRecord,
    ReferenceFieldSpec,
)

WS_EN = 100
OWNER = "owner-guid"
ITEM = "11111111-1111-1111-1111-111111111111"


class _FakeMultiString:
    def __init__(self, data=None):
        self._data = dict(data or {})

    def get_String(self, ws_handle):
        return types.SimpleNamespace(Text=self._data.get(ws_handle))


class _FakePossibility:
    def __init__(self, guid, name="", is_protected=False, owner=None):
        self.Guid = guid
        self.guid = guid
        self.Name = _FakeMultiString({WS_EN: name} if name else {})
        self.Abbreviation = _FakeMultiString()
        self.Description = _FakeMultiString()
        self.IsProtected = is_protected
        self.Owner = owner
        self.OwningPossibility = owner
        self.SubPossibilitiesOS = []


class _FakeTargetList:
    def __init__(self, items=()):
        self.PossibilitiesOS = list(items)


def _spec(target_list):
    return ReferenceFieldSpec(
        owner_class="LexSense",
        field_name="SenseTypeRA",
        cardinality=ReferenceCardinality.ATOMIC,
        target_list_path=lambda target: target_list,
        hierarchical=False,
    )


def _record(action, **kw):
    return ReferenceDecisionRecord(
        owner_kind="LexSense", owner_guid=OWNER, field_name="SenseTypeRA",
        action=action, item_name="Water", item_guid=ITEM, **kw)


def _ctx(*records, owner_guid=""):
    item = types.SimpleNamespace(
        reference_decisions=tuple(records), owner_guid=owner_guid)
    return types.SimpleNamespace(
        _planned_reference_decisions=references.index_planned_reference_decisions(
            [item]))


def _decide(ctx, source_item, spec, dropped=None, cache=None):
    return references.decide_or_planned(
        source_item, object(), spec, cache if cache is not None else {},
        owner_guid=OWNER, owner_label="sense", dropped=dropped, context=ctx)


# ---------------------------------------------------------------------------
# Single-sourced OVERWRITE field sets
# ---------------------------------------------------------------------------

def test_overwrite_ref_field_sets_are_single_sourced():
    assert preview._OVERWRITE_SENSE_REF_FIELDS is references.OVERWRITE_SENSE_REF_FIELDS
    assert transfer._OVERWRITE_SENSE_REF_FIELDS is references.OVERWRITE_SENSE_REF_FIELDS
    assert preview._OVERWRITE_ENTRY_REF_FIELDS is references.OVERWRITE_ENTRY_REF_FIELDS
    assert transfer._OVERWRITE_ENTRY_REF_FIELDS is references.OVERWRITE_ENTRY_REF_FIELDS
    assert references.OVERWRITE_SENSE_REF_FIELDS == frozenset(
        {"SenseTypeRA", "DoNotPublishInRC", "DoNotShowMainEntryInRC"})
    assert references.OVERWRITE_ENTRY_REF_FIELDS == frozenset(
        {"DoNotPublishInRC", "DoNotShowMainEntryInRC"})


# ---------------------------------------------------------------------------
# Index
# ---------------------------------------------------------------------------

def test_index_first_record_wins_and_aliases_parent_owner():
    first = _record(ReferenceAction.CREATE)
    second = _record(ReferenceAction.LINK, planned=True)
    index = references.index_planned_reference_decisions([
        types.SimpleNamespace(reference_decisions=(first, second),
                              owner_guid="parent-entry")])
    assert index[(OWNER, "SenseTypeRA", ITEM)] is first
    # SENSE-overwrite alias: Move stamps the parent entry GUID as owner.
    assert index[("parent-entry", "SenseTypeRA", ITEM)] is first


def test_index_skips_records_without_item_guid():
    rec = ReferenceDecisionRecord(
        owner_kind="LexSense", owner_guid=OWNER, field_name="SenseTypeRA",
        action=ReferenceAction.CREATE)
    assert references.index_planned_reference_decisions(
        [types.SimpleNamespace(reference_decisions=(rec,))]) == {}


# ---------------------------------------------------------------------------
# Planned decisions are applied, not re-decided
# ---------------------------------------------------------------------------

def test_planned_refusal_does_not_reopen_as_create():
    """Preview refused (REPORT_DROPPED); at Move time the target list now
    exists and a fresh decision would CREATE. The refusal must stand."""
    source_item = _FakePossibility(ITEM, name="Water")
    spec = _spec(_FakeTargetList([]))  # fresh decide would CREATE here
    ctx = _ctx(_record(ReferenceAction.REPORT_DROPPED,
                       reason="target list absent"))
    dropped = []
    decision = _decide(ctx, source_item, spec, dropped=dropped)
    assert decision.action == ReferenceAction.REPORT_DROPPED
    assert decision.target_item is None
    assert [d.reason for d in dropped] == ["target list absent"]
    assert dropped[0].owner_guid == OWNER


def test_planned_diverged_drop_still_links_recorded_target():
    source_item = _FakePossibility(ITEM, name="Water")
    target_item = _FakePossibility(ITEM, name="Aqua", is_protected=True)
    spec = _spec(_FakeTargetList([target_item]))
    ctx = _ctx(_record(ReferenceAction.REPORT_DROPPED,
                       target_guid=ITEM, reason="shared-default diverged"))
    decision = _decide(ctx, source_item, spec, dropped=[])
    assert decision.action == ReferenceAction.REPORT_DROPPED
    assert decision.target_item is target_item


def test_planned_link_rebinds_by_guid():
    source_item = _FakePossibility(ITEM, name="Water")
    target_item = _FakePossibility(ITEM, name="Water")
    spec = _spec(_FakeTargetList([target_item]))
    ctx = _ctx(_record(ReferenceAction.LINK, target_guid=ITEM))
    decision = _decide(ctx, source_item, spec)
    assert decision.action == ReferenceAction.LINK
    assert decision.target_item is target_item


def test_planned_link_absent_at_move_is_reported_not_created():
    """Stale plan: Preview planned a LINK (item created earlier in the run
    was expected); it is absent at Move. Report, never re-decide CREATE."""
    source_item = _FakePossibility(ITEM, name="Water")
    spec = _spec(_FakeTargetList([]))
    ctx = _ctx(_record(ReferenceAction.LINK, planned=True))
    dropped = []
    decision = _decide(ctx, source_item, spec, dropped=dropped)
    assert decision.action == ReferenceAction.REPORT_DROPPED
    assert "stale plan" in dropped[0].reason


def test_planned_create_rebuilds_ancestor_chain():
    root = _FakePossibility("root-guid", name="Root")
    leaf = _FakePossibility(ITEM, name="Water", owner=root)
    spec = _spec(_FakeTargetList([]))
    ctx = _ctx(_record(ReferenceAction.CREATE))
    decision = _decide(ctx, leaf, spec)
    assert decision.action == ReferenceAction.CREATE
    assert decision.ancestors_to_create == (root, leaf)


def test_planned_create_already_present_links_instead():
    source_item = _FakePossibility(ITEM, name="Water")
    target_item = _FakePossibility(ITEM, name="Water")
    spec = _spec(_FakeTargetList([target_item]))
    ctx = _ctx(_record(ReferenceAction.CREATE))
    decision = _decide(ctx, source_item, spec)
    assert decision.action == ReferenceAction.LINK
    assert decision.target_item is target_item


def test_planned_update_applies_even_if_now_identical():
    """Preview decided UPDATE (diverged then); fields match now, so a fresh
    decision would LINK. Move applies Preview's UPDATE."""
    source_item = _FakePossibility(ITEM, name="Water")
    target_item = _FakePossibility(ITEM, name="Water")
    spec = _spec(_FakeTargetList([target_item]))
    ctx = _ctx(_record(ReferenceAction.UPDATE, target_guid=ITEM))
    decision = _decide(ctx, source_item, spec)
    assert decision.action == ReferenceAction.UPDATE
    assert decision.target_item is target_item


def test_no_planned_record_decides_fresh():
    source_item = _FakePossibility(ITEM, name="Water")
    spec = _spec(_FakeTargetList([]))
    decision = _decide(types.SimpleNamespace(), source_item, spec)
    assert decision.action == ReferenceAction.CREATE


def test_record_for_other_owner_does_not_apply():
    source_item = _FakePossibility(ITEM, name="Water")
    spec = _spec(_FakeTargetList([]))
    ctx = _ctx(_record(ReferenceAction.REPORT_DROPPED, reason="refused"))
    decision = references.decide_or_planned(
        source_item, object(), spec, {}, owner_guid="someone-else",
        dropped=[], context=ctx)
    assert decision.action == ReferenceAction.CREATE


# ---------------------------------------------------------------------------
# Preview/Move parity + record enrichment
# ---------------------------------------------------------------------------

def test_preview_record_round_trips_to_same_move_decision():
    """Decide in a planning cache, flatten to a record, then apply the
    record on Move against the unchanged target: same action, and the
    record carries target_guid/reason for reconstruction."""
    source_item = _FakePossibility(ITEM, name="Water")
    target_item = _FakePossibility(ITEM, name="Aqua", is_protected=True)
    spec = _spec(_FakeTargetList([target_item]))
    planning_cache = references.mark_planning_cache({})
    preview_decision = references.decide_reference(
        source_item, object(), spec, planning_cache,
        owner_guid=OWNER, dropped=[])
    record = categories._reference_decision_record(
        "LexSense", OWNER, spec, preview_decision)
    assert record.action == ReferenceAction.REPORT_DROPPED
    assert record.target_guid == ITEM
    assert record.reason == "shared-default diverged"

    move_decision = _decide(_ctx(record), source_item, spec, dropped=[])
    assert move_decision.action == preview_decision.action
    assert move_decision.target_item is target_item
