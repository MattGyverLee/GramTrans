"""Issue #310 phase 2: VirtualOrdering reproduction + census promotion.

Transfer: orderings queue at the owner walk sites and reproduce in a
final pass (owners/items settled), member GUIDs remapped through
identity_remap, sequence preserved and read back; anything that cannot
arrive is a dropped record, never silent. Census: VirtualOrdering is in
in_scope_classes and its SourceRA/Field/ItemsRS compare on the field
plane, ItemsRS as a sequence.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

_ROOT = Path(__file__).resolve().parents[2]
for _p in (_ROOT, _ROOT / "src"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from gramtrans.Lib import census, virtual_ordering  # noqa: E402

OWNER = "eeeeeeee-0000-0000-0000-eeeeeeee0001"
ITEM_A = "11111111-0000-0000-0000-111111110001"
ITEM_B = "22222222-0000-0000-0000-222222220002"
ITEM_GONE = "33333333-0000-0000-0000-333333330003"
VO_GUID = "aaaaaaaa-0000-0000-0000-aaaaaaaa0001"


def _obj(guid, **kw):
    return SimpleNamespace(Guid=guid, guid=guid, **kw)


class _FakeOps:
    """flexicon VirtualOrderingOperations shape: GetByField/Create/Apply."""

    def __init__(self, target):
        self.target = target
        self.created = []

    def GetByField(self, source, field):
        for vo in self.target.orderings:
            if vo.SourceRA is source and vo.Field == field:
                return vo
        return None

    def Create(self, source, field, guid=None):
        vo = _obj(guid or "minted", SourceRA=source, Field=field, ItemsRS=[])
        self.target.orderings.append(vo)
        self.created.append(vo)
        return vo

    def ApplySyncableProperties(self, vo, props, ws_map=None, fill_gaps=False):
        vo.ItemsRS = [self.target.objects[g] for g in props["MemberGuids"]]


class _FakeTarget:
    def __init__(self, objects=()):
        self.objects = {o.guid.lower(): o for o in objects}
        self.orderings = []
        self.VirtualOrdering = _FakeOps(self)

    def get_object_by_guid(self, guid):
        return self.objects.get(str(guid).lower())


def _ctx(monkeypatch, ordering, target, copy_set=None):
    entry = ordering.SourceRA
    monkeypatch.setattr(
        virtual_ordering, "_virtual_order_index",
        lambda _ctx: {entry.guid.lower(): [ordering]})
    return SimpleNamespace(
        target_handle=target, _copy_set=copy_set or {}), entry


def _ordering(items, field="Subentries"):
    entry = _obj(OWNER, Name="lion")
    return _obj(VO_GUID, SourceRA=entry, Field=field,
                ItemsRS=[_obj(g) for g in items])


def test_reproduce_creates_ordering_preserving_guid_and_sequence(monkeypatch):
    owner_tgt, a, b = _obj(OWNER), _obj(ITEM_A), _obj(ITEM_B)
    target = _FakeTarget([owner_tgt, a, b])
    ordering = _ordering([ITEM_B, ITEM_A])  # custom order, not sorted
    ctx, entry = _ctx(monkeypatch, ordering, target, {OWNER: owner_tgt})
    dropped: list = []
    virtual_ordering.queue_virtual_orderings("LexEntry", entry, ctx, dropped)
    assert dropped == [] and target.orderings == []  # queued, not written yet
    virtual_ordering.reproduce_virtual_orderings(ctx, dropped)
    assert dropped == []
    assert len(target.orderings) == 1
    vo = target.orderings[0]
    assert vo.guid == VO_GUID
    assert vo.SourceRA is owner_tgt
    assert vo.Field == "Subentries"
    assert [i.guid for i in vo.ItemsRS] == [ITEM_B, ITEM_A]


def test_reproduce_remaps_member_guids_through_identity_remap(monkeypatch):
    remapped = "99999999-0000-0000-0000-999999990009"
    owner_tgt, a = _obj(OWNER), _obj(remapped)
    target = _FakeTarget([owner_tgt, a])
    ctx, entry = _ctx(monkeypatch, _ordering([ITEM_A]), target,
                      {OWNER: owner_tgt})
    dropped: list = []
    virtual_ordering.queue_virtual_orderings("LexEntry", entry, ctx, dropped)
    virtual_ordering.reproduce_virtual_orderings(
        ctx, dropped, identity_remap={ITEM_A: remapped})
    assert dropped == []
    assert [i.guid for i in target.orderings[0].ItemsRS] == [remapped]


def test_unresolvable_item_reported_and_rest_still_written(monkeypatch):
    owner_tgt, a = _obj(OWNER), _obj(ITEM_A)
    target = _FakeTarget([owner_tgt, a])
    ctx, entry = _ctx(
        monkeypatch, _ordering([ITEM_A, ITEM_GONE]), target,
        {OWNER: owner_tgt})
    dropped: list = []
    virtual_ordering.queue_virtual_orderings("LexEntry", entry, ctx, dropped)
    virtual_ordering.reproduce_virtual_orderings(ctx, dropped)
    assert len(dropped) == 1
    assert dropped[0].item_guid == ITEM_GONE
    assert dropped[0].field_name == "Subentries"
    assert "not in target" in dropped[0].reason
    assert [i.guid for i in target.orderings[0].ItemsRS] == [ITEM_A]


def test_preview_plan_reports_unresolvable_and_writes_nothing(monkeypatch):
    target = _FakeTarget([_obj(ITEM_A)])
    ctx, entry = _ctx(
        monkeypatch, _ordering([ITEM_A, ITEM_GONE]), target,
        {OWNER: True, ITEM_A: True})  # Preview copy-set placeholders
    dropped: list = []
    virtual_ordering.queue_virtual_orderings("LexEntry", entry, ctx, dropped)
    virtual_ordering.plan_virtual_orderings(ctx, dropped)
    assert [d.item_guid for d in dropped] == [ITEM_GONE]
    assert target.orderings == []


def test_owner_not_in_target_reported(monkeypatch):
    target = _FakeTarget([_obj(ITEM_A)])
    ctx, entry = _ctx(monkeypatch, _ordering([ITEM_A]), target)
    dropped: list = []
    virtual_ordering.queue_virtual_orderings("LexEntry", entry, ctx, dropped)
    virtual_ordering.reproduce_virtual_orderings(ctx, dropped)
    assert len(dropped) == 1
    assert "owner not in target" in dropped[0].reason
    assert target.orderings == []


def test_existing_target_ordering_updated_not_duplicated(monkeypatch):
    owner_tgt, a, b = _obj(OWNER), _obj(ITEM_A), _obj(ITEM_B)
    target = _FakeTarget([owner_tgt, a, b])
    existing = _obj("existing-vo", SourceRA=owner_tgt,
                    Field="Subentries", ItemsRS=[a])
    target.orderings.append(existing)
    ctx, entry = _ctx(monkeypatch, _ordering([ITEM_B, ITEM_A]), target,
                      {OWNER: owner_tgt})
    dropped: list = []
    virtual_ordering.queue_virtual_orderings("LexEntry", entry, ctx, dropped)
    virtual_ordering.reproduce_virtual_orderings(ctx, dropped)
    assert dropped == []
    assert target.orderings == [existing]
    assert [i.guid for i in existing.ItemsRS] == [ITEM_B, ITEM_A]


def test_write_failure_is_write_failed_drop(monkeypatch):
    owner_tgt, a = _obj(OWNER), _obj(ITEM_A)
    target = _FakeTarget([owner_tgt, a])

    def _boom(vo, props, **kw):
        raise RuntimeError("LCM refused")

    target.VirtualOrdering.ApplySyncableProperties = _boom
    ctx, entry = _ctx(monkeypatch, _ordering([ITEM_A]), target,
                      {OWNER: owner_tgt})
    dropped: list = []
    virtual_ordering.queue_virtual_orderings("LexEntry", entry, ctx, dropped)
    virtual_ordering.reproduce_virtual_orderings(ctx, dropped)
    assert len(dropped) == 1
    assert dropped[0].reason.startswith("WRITE_FAILED")


def test_silent_noop_write_caught_by_readback(monkeypatch):
    owner_tgt, a = _obj(OWNER), _obj(ITEM_A)
    target = _FakeTarget([owner_tgt, a])
    target.VirtualOrdering.ApplySyncableProperties = lambda vo, props, **kw: None
    ctx, entry = _ctx(monkeypatch, _ordering([ITEM_A]), target,
                      {OWNER: owner_tgt})
    dropped: list = []
    virtual_ordering.queue_virtual_orderings("LexEntry", entry, ctx, dropped)
    virtual_ordering.reproduce_virtual_orderings(ctx, dropped)
    assert len(dropped) == 1
    assert dropped[0].reason.startswith("WRITE_FAILED")


def test_queue_dedupes_and_final_pass_drains(monkeypatch):
    owner_tgt, a = _obj(OWNER), _obj(ITEM_A)
    target = _FakeTarget([owner_tgt, a])
    ctx, entry = _ctx(monkeypatch, _ordering([ITEM_A]), target,
                      {OWNER: owner_tgt})
    dropped: list = []
    virtual_ordering.queue_virtual_orderings("LexEntry", entry, ctx, dropped)
    virtual_ordering.queue_virtual_orderings("LexEntry", entry, ctx, dropped)
    virtual_ordering.reproduce_virtual_orderings(ctx, dropped)
    virtual_ordering.reproduce_virtual_orderings(ctx, dropped)
    assert dropped == []
    assert len(target.orderings) == 1


def test_build_index_groups_by_source_guid():
    owner = SimpleNamespace(Guid="d1", guid="d1")
    other = SimpleNamespace(Guid="d2", guid="d2")
    vo1 = SimpleNamespace(SourceRA=owner, Field="Subentries")
    vo2 = SimpleNamespace(Source=other, Field="SensesOS")
    idx = {}
    for vo in (vo1, vo2):
        src = virtual_ordering._source_ref(vo)
        key = virtual_ordering._references._guid_str(src).lower()
        idx.setdefault(key, []).append(vo)
    assert len(idx["d1"]) == 1
    assert len(idx["d2"]) == 1


# ---- census promotion -------------------------------------------------------

def test_virtual_ordering_in_scope_only():
    from debug.fullsweep import coverage as C

    floor = C.load_coverage_floor()
    assert "VirtualOrdering" in floor.in_scope_classes
    assert "VirtualOrdering" not in floor.excluded_present_unmeasured
    assert census.REQUIRED_CLASS_COUNT == 82  # 80 here + StStyle (#311) + CmBaseAnnotation (#312)
    cl = census.derive_class_list()
    assert "VirtualOrdering" in cl.required_classes
    cmap = C.load_class_category_map()
    assert cmap.categories_for("VirtualOrdering") == ("affixes", "stems")


def test_field_plane_compares_owner_field_and_item_sequence():
    from debug.fullsweep import compare, fieldplane as FP

    def _compare(field, src, tgt, *, field_type):
        return FP.compare_field(
            "VirtualOrdering", field, src, tgt,
            ws_mapping=compare.build_writing_system_mapping(["en"], ["en"]),
            source_ws_keys=frozenset({"en"}),
            target_ws_keys=frozenset({"en"}),
            target_ws_tags=("en",),
            field_type=field_type,
        )

    assert _compare("SourceRA", OWNER, OWNER,
                    field_type="ReferenceAtom").verdict == compare.LINK_RESOLVED
    assert _compare("SourceRA", OWNER, ITEM_A,
                    field_type="ReferenceAtom").verdict != compare.LINK_RESOLVED
    assert _compare("Field", "Subentries", "Subentries",
                    field_type="Unicode").verdict == compare.EQUAL
    assert _compare("Field", "Subentries", "SensesOS",
                    field_type="Unicode").verdict == FP.DISTORTED
    # ItemsRS is a SEQUENCE: same members reordered is a finding, and a
    # member missing in the target is a finding (never a clean pass).
    assert _compare("ItemsRS", [ITEM_B, ITEM_A], [ITEM_B, ITEM_A],
                    field_type="ReferenceSequence").verdict == compare.EQUAL
    assert _compare("ItemsRS", [ITEM_B, ITEM_A], [ITEM_A, ITEM_B],
                    field_type="ReferenceSequence").verdict == FP.DISTORTED
    assert _compare("ItemsRS", [ITEM_A, ITEM_GONE], [ITEM_A],
                    field_type="ReferenceSequence").verdict == FP.DISTORTED


def test_corpus_still_lists_virtual_ordering_instances():
    corpus = json.loads(
        (_ROOT / "specs/035-fullsweep-fidelity/contracts"
         / "class-presence-corpus.json").read_text(encoding="utf-8"))
    assert corpus["corpus"]["instances"].get("VirtualOrdering") == 73
