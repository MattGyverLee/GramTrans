"""Issue #283 remainder: decide-once for MsEnvFeaturesOA, APRs, owned
children, pictures, and the POS create predicate.

Preview records the decision; Move applies it -- refusals never reopen,
planned LINK/CREATE with a vanished target is a stale plan, no record
keeps the fresh-decide fallback."""
from types import SimpleNamespace

from test_028_msenv_feature_struct import (
    _FakeAffixAllomorph,
    _FakeCtx,
    _FakeFeatStruc,
    _FakeNewAffixAllomorph,
    _FakeTarget,
    _src_spec,
    _target_with_closed,
)

from gramtrans.Lib import categories, owned, pictures
from gramtrans.Lib.models import ReferenceAction, ReferenceDecisionRecord


def _index(records):
    return {(r.owner_guid, r.field_name, r.item_guid): r for r in records}


# ---------------------------------------------------------------------------
# MsEnvFeaturesOA: spec-GUID records, refusal stands, LINK stale
# ---------------------------------------------------------------------------

def test_msenv_planned_refusal_stands_when_value_appears():
    # Preview: value absent -> REPORT_DROPPED keyed by spec GUID.
    src = _FakeAffixAllomorph(
        "allo", msenv_features=_FakeFeatStruc(
            "fs", specs=[_src_spec("spec-1", "feat", "val-1")]))
    records = owned._plan_msenv_features_oa(
        src, _FakeCtx(_FakeTarget(features=[])), [])
    assert [(r.action, r.item_guid) for r in records] == [
        (ReferenceAction.REPORT_DROPPED, "spec-1")]
    # Move: value now present; refusal stands, nothing written.
    target, _f, _v = _target_with_closed("feat", "val-1")
    ctx = _FakeCtx(target)
    ctx._planned_reference_decisions = _index(records)
    new_allo = _FakeNewAffixAllomorph("allo")
    dropped: list = []
    owned._reproduce_msenv_features_oa(src, new_allo, ctx, "tag", {}, dropped)
    assert new_allo.MsEnvFeaturesOA is None
    assert [d.reason for d in dropped] == [records[0].reason]


def test_msenv_planned_link_stale_when_value_vanishes():
    target, _f, _v = _target_with_closed("feat", "val-1")
    src = _FakeAffixAllomorph(
        "allo", msenv_features=_FakeFeatStruc(
            "fs", specs=[_src_spec("spec-1", "feat", "val-1")]))
    records = owned._plan_msenv_features_oa(src, _FakeCtx(target), [])
    assert records[0].action == ReferenceAction.LINK
    assert records[0].item_guid == "spec-1"
    assert records[0].target_guid == "val-1"
    ctx = _FakeCtx(_FakeTarget(features=[]))
    ctx._planned_reference_decisions = _index(records)
    new_allo = _FakeNewAffixAllomorph("allo")
    dropped: list = []
    owned._reproduce_msenv_features_oa(src, new_allo, ctx, "tag", {}, dropped)
    assert new_allo.MsEnvFeaturesOA is None
    assert len(dropped) == 1
    assert "stale plan" in dropped[0].reason


# ---------------------------------------------------------------------------
# APR: record carries members; Move defers, flush settles
# ---------------------------------------------------------------------------

def _obj(guid, **attrs):
    return SimpleNamespace(guid=guid, Guid=guid, **attrs)


def _apr_ctx(copy_set, records=()):
    created = []

    class _Coll(list):
        def Add(self, obj):
            self.append(obj)

    def _create(guid):
        apr = _obj(guid, FirstAllomorphRA=None,
                   RestOfAllosRS=_Coll(), AllomorphsRS=_Coll())
        created.append(apr)
        return apr

    lang = SimpleNamespace(MorphologicalDataOA=SimpleNamespace(
        AdhocCoProhibitionsOC=_Coll()))
    ctx = SimpleNamespace(
        source_handle=SimpleNamespace(),
        target_handle=SimpleNamespace(
            Cache=SimpleNamespace(LangProject=lang, DefaultAnalWs=1)),
        _copy_set=copy_set,
        _planned_reference_decisions=_index(records),
    )
    return ctx, created, _create


def _apr_source(monkeypatch):
    apr = _obj("apr-1", ClassName="MoAlloAdhocProhib",
               FirstAllomorphRA=_obj("allo-a"),
               RestOfAllosRS=[_obj("allo-b")], AllomorphsRS=[])
    monkeypatch.setattr(owned, "_source_aprs", lambda _s: [apr])
    return apr


def test_apr_plan_record_carries_members(monkeypatch):
    _apr_source(monkeypatch)
    ctx, _created, _create = _apr_ctx(
        {"allo-a": _obj("allo-a"), "allo-b": _obj("allo-b")})
    records = owned._plan_aprs_for_allomorph_decisions(
        _obj("allo-a"), ctx, {}, [])
    assert len(records) == 1
    assert records[0].action == ReferenceAction.CREATE
    assert records[0].members == (
        ("FirstAllomorphRA", "allo-a"), ("RestOfAllosRS", "allo-b"))


def test_apr_planned_create_defers_then_flush_creates(monkeypatch):
    _apr_source(monkeypatch)
    record = ReferenceDecisionRecord(
        owner_kind="MoAlloAdhocProhib", owner_guid="apr-1",
        field_name="AdhocCoProhibitionsOC", action=ReferenceAction.CREATE,
        item_guid="apr-1",
        members=(("FirstAllomorphRA", "allo-a"),
                 ("RestOfAllosRS", "allo-b")))
    copy_set = {"allo-a": _obj("allo-a")}
    ctx, created, create = _apr_ctx(copy_set, [record])
    monkeypatch.setattr(
        owned, "_get_owned_factory",
        lambda *_a: SimpleNamespace(Create=create))
    cache: dict = {}
    dropped: list = []
    # Member allo-b not yet copied: defer, no drop, no create.
    owned._reproduce_aprs_for_allomorph(
        _obj("allo-a"), ctx, "tag", cache, dropped)
    assert created == [] and dropped == []
    # Copy set grows; flush creates wiring exactly the recorded members.
    copy_set["allo-b"] = _obj("allo-b")
    owned.flush_pending_aprs(ctx, "tag", cache, dropped)
    assert len(created) == 1
    assert created[0].FirstAllomorphRA.Guid == "allo-a"
    assert dropped == []


def test_apr_flush_reports_member_that_never_arrived(monkeypatch):
    _apr_source(monkeypatch)
    record = ReferenceDecisionRecord(
        owner_kind="MoAlloAdhocProhib", owner_guid="apr-1",
        field_name="AdhocCoProhibitionsOC", action=ReferenceAction.CREATE,
        item_guid="apr-1",
        members=(("FirstAllomorphRA", "allo-a"),
                 ("RestOfAllosRS", "allo-b")))
    ctx, created, create = _apr_ctx({"allo-a": _obj("allo-a")}, [record])
    monkeypatch.setattr(
        owned, "_get_owned_factory",
        lambda *_a: SimpleNamespace(Create=create))
    cache: dict = {}
    dropped: list = []
    owned._reproduce_aprs_for_allomorph(
        _obj("allo-a"), ctx, "tag", cache, dropped)
    owned.flush_pending_aprs(ctx, "tag", cache, dropped)
    assert created == []
    assert [(d.field_name, d.item_guid, d.reason) for d in dropped] == [
        ("RestOfAllosRS", "allo-b", "member not in copy set")]


# ---------------------------------------------------------------------------
# Owned children: planned REPORT applied; OWNER_PLUS_TYPE decided once
# ---------------------------------------------------------------------------

def test_owned_child_planned_report_skips_child(monkeypatch):
    child = _obj("child-1", ClassName="LexEtymology")
    owner = _obj("entry-1", ClassName="LexEntry", EtymologyOS=[child])
    record = ReferenceDecisionRecord(
        owner_kind="LexEntry", owner_guid="entry-1",
        field_name="EtymologyOS", action=ReferenceAction.REPORT_DROPPED,
        item_guid="child-1", reason="no translation type available in target")
    ctx = SimpleNamespace(
        source_handle=None, target_handle=None,
        _planned_reference_decisions=_index([record]), _copy_set={})
    copied = []
    monkeypatch.setattr(
        owned, "_copy_one_owned_child",
        lambda *a, **k: copied.append(a) or None)
    dropped: list = []
    owned.walk_owned_children(
        owner, _obj("entry-1"), ctx, "tag", {}, dropped,
        owning_fields={"EtymologyOS"})
    assert copied == []
    assert [d.reason for d in dropped] == [record.reason]


def test_owner_plus_type_decision_no_type_no_fallback(monkeypatch):
    from gramtrans.Lib.models import OwnedCreateKind

    spec = SimpleNamespace(
        create_kind=OwnedCreateKind.OWNER_PLUS_TYPE,
        type_ref_field="TypeRA",
        child_refs=[SimpleNamespace(
            field_name="TypeRA", target_list_path=lambda _t: None)])
    child = _obj("tr-1", TypeRA=_obj("type-1"))
    type_record = ReferenceDecisionRecord(
        owner_kind="CmTranslation", owner_guid="tr-1", field_name="TypeRA",
        action=ReferenceAction.REPORT_DROPPED, item_guid="type-1",
        reason="not present")
    monkeypatch.setattr(owned, "_first_available_item", lambda _p: None)
    ctx = SimpleNamespace(target_handle=SimpleNamespace())
    action, reason = owned._decide_owned_child_create(
        spec, child, ctx, [type_record])
    assert action == ReferenceAction.REPORT_DROPPED
    assert reason == "no translation type available in target"
    # Fallback exists -> CREATE with substitution named.
    monkeypatch.setattr(
        owned, "_first_available_item", lambda _p: _obj("type-2"))
    action, reason = owned._decide_owned_child_create(
        spec, child, ctx, [type_record])
    assert action == ReferenceAction.CREATE
    assert "substituted" in reason


# ---------------------------------------------------------------------------
# Pictures: planned refusal stands; planned CREATE stale when unreadable
# ---------------------------------------------------------------------------

def test_picture_plan_records_report_dropped(monkeypatch):
    pic = _obj("pic-1", PictureFileRA=None)
    sense = _obj("sense-1", PicturesOS=[pic])
    monkeypatch.setattr(
        pictures, "_source_image_path", lambda *_a: "/nonexistent/x.png")
    monkeypatch.setattr(pictures, "_source_status", lambda _p: "unreadable")
    monkeypatch.setattr(pictures, "_picture_label", lambda *_a: "pic")
    dropped: list = []
    records = pictures.plan_sense_picture_decisions(
        sense, SimpleNamespace(source_handle=None), {}, dropped)
    assert [(r.action, r.item_guid) for r in records] == [
        (ReferenceAction.REPORT_DROPPED, "pic-1")]
    assert records[0].reason
    assert len(dropped) == 1


# ---------------------------------------------------------------------------
# POS create predicate: ancestor-aware
# ---------------------------------------------------------------------------

def test_can_create_target_pos_walks_ancestors(monkeypatch):
    parent = _obj("pos-parent")
    child = _obj("pos-child", Owner=parent)
    monkeypatch.setattr(categories, "_owner_is_pos", lambda o: o is parent)
    monkeypatch.setattr(
        categories, "_resolve_target_pos", lambda *a, **k: None)
    monkeypatch.setattr(
        categories, "target_has_pos_create_infra", lambda _t: True)
    assert categories.can_create_target_pos(None, child)
    # No factory -> executor would fail -> predicate says no.
    monkeypatch.setattr(
        categories, "target_has_pos_create_infra", lambda _t: False)
    assert not categories.can_create_target_pos(None, child)
    # Ancestor already in target -> creatable even without factory for
    # the child check order: child absent + no factory still fails.
    monkeypatch.setattr(
        categories, "_resolve_target_pos",
        lambda _t, guid, **k: _obj(guid) if guid == "pos-parent" else None)
    assert not categories.can_create_target_pos(None, child)
    monkeypatch.setattr(
        categories, "target_has_pos_create_infra", lambda _t: True)
    assert categories.can_create_target_pos(None, child)
