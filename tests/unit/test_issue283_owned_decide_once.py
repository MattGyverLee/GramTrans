"""Issue #283 -- owned hung fields decided once; Move applies the record.

Each allomorph-hung field (PhoneEnvRC, StemNameRA, MsEnvPartOfSpeechRA,
InflectionClassesRC, PositionRS) now has ONE decision core both twins
call; Preview records the decision (REPORT_DROPPED included, with its
reason) and Move consults that planned record first: a planned refusal
is never reopened by a target that changed since Preview, and a planned
LINK whose target vanished is a stale plan, not a silent re-decision.
APR's copy-set gate logic is single-sourced (`_decide_apr_members`).
"""
from __future__ import annotations

import types

from gramtrans.Lib import categories, owned, references
from gramtrans.Lib.models import ReferenceAction, ReferenceDecisionRecord


class _Obj:
    def __init__(self, guid, **kw):
        self.Guid = guid
        self.guid = guid
        for k, v in kw.items():
            setattr(self, k, v)


class _Coll(list):
    def Add(self, item):
        self.append(item)


def _target(envs=(), pos_list=()):
    lp = types.SimpleNamespace(
        PhonologicalDataOA=types.SimpleNamespace(EnvironmentsOS=list(envs)),
        MorphologicalDataOA=types.SimpleNamespace(
            AdhocCoProhibitionsOC=_Coll()),
    )
    return types.SimpleNamespace(
        Cache=types.SimpleNamespace(LangProject=lp),
        POS=types.SimpleNamespace(GetAll=lambda recursive=False: list(pos_list)),
    )


def _ctx(target, records=()):
    ctx = types.SimpleNamespace(
        source_handle=_target(), target_handle=target, _ws_map={},
        _copy_set={})
    if records:
        ctx._planned_reference_decisions = (
            references.index_planned_reference_decisions(
                [types.SimpleNamespace(reference_decisions=tuple(records),
                                       owner_guid="")]))
    return ctx


def _allo(guid="allo-1", **kw):
    base = dict(PhoneEnvRC=[], StemNameRA=None)
    base.update(kw)
    return _Obj(guid, **base)


# ---------------------------------------------------------------------------
# PhoneEnvRC: plan records the decision; Move applies it
# ---------------------------------------------------------------------------

def test_phone_env_plan_records_link_and_refusal_with_reason():
    present = _Obj("env-1")
    absent = _Obj("env-2")
    src = _allo(PhoneEnvRC=[present, absent])
    ctx = _ctx(_target(envs=[_Obj("env-1")]))
    dropped = []
    records = owned._plan_phone_env_rc_decisions(src, ctx, dropped)
    assert [(r.action, r.item_guid) for r in records] == [
        (ReferenceAction.LINK, "env-1"),
        (ReferenceAction.REPORT_DROPPED, "env-2"),
    ]
    assert records[0].target_guid == "env-1"
    assert "not present in target" in records[1].reason
    assert len(dropped) == 1


def test_phone_env_planned_refusal_not_reopened_when_env_appears():
    src_env = _Obj("env-1")
    src = _allo(PhoneEnvRC=[src_env])
    # Preview: env absent -> refusal recorded.
    plan_ctx = _ctx(_target(envs=[]))
    records = owned._plan_phone_env_rc_decisions(src, plan_ctx, [])
    assert records[0].action == ReferenceAction.REPORT_DROPPED
    # Move: env has since appeared; the refusal must stand, no link.
    move_ctx = _ctx(_target(envs=[_Obj("env-1")]), records)
    new_allo = _allo(PhoneEnvRC=_Coll())
    dropped = []
    owned._reproduce_phone_env_rc(src, new_allo, move_ctx, dropped)
    assert list(new_allo.PhoneEnvRC) == []
    assert [d.reason for d in dropped] == [records[0].reason]


def test_phone_env_planned_link_absent_at_move_is_stale_plan():
    src = _allo(PhoneEnvRC=[_Obj("env-1")])
    record = ReferenceDecisionRecord(
        owner_kind="MoForm", owner_guid="allo-1", field_name="PhoneEnvRC",
        action=ReferenceAction.LINK, item_guid="env-1", target_guid="env-1")
    ctx = _ctx(_target(envs=[]), [record])
    new_allo = _allo(PhoneEnvRC=_Coll())
    dropped = []
    owned._reproduce_phone_env_rc(src, new_allo, ctx, dropped)
    assert list(new_allo.PhoneEnvRC) == []
    assert "stale plan" in dropped[0].reason


def test_phone_env_preview_move_parity_unchanged_target():
    src = _allo(PhoneEnvRC=[_Obj("env-1"), _Obj("env-2")])
    target = _target(envs=[_Obj("env-1")])
    plan_dropped = []
    records = owned._plan_phone_env_rc_decisions(
        src, _ctx(target), plan_dropped)
    new_allo = _allo(PhoneEnvRC=_Coll())
    move_dropped = []
    owned._reproduce_phone_env_rc(
        src, new_allo, _ctx(target, records), move_dropped)
    assert [e.Guid for e in new_allo.PhoneEnvRC] == ["env-1"]
    assert [d.reason for d in move_dropped] == [d.reason for d in plan_dropped]


# ---------------------------------------------------------------------------
# StemNameRA / PositionRS share the same decide-once shape
# ---------------------------------------------------------------------------

def test_position_rs_plan_and_move_share_decision():
    src = _allo(PositionRS=[_Obj("env-1"), _Obj("env-2")])
    target = _target(envs=[_Obj("env-2")])
    records = owned._plan_position_rs(src, _ctx(target), [])
    assert [r.action for r in records] == [
        ReferenceAction.REPORT_DROPPED, ReferenceAction.LINK]
    new_allo = _allo(PositionRS=_Coll())
    dropped = []
    owned._reproduce_position_rs(src, new_allo, _ctx(target, records), dropped)
    assert [e.Guid for e in new_allo.PositionRS] == ["env-2"]
    assert len(dropped) == 1


def test_stem_name_planned_refusal_not_reopened():
    src_sn = _Obj("sn-1")
    src_pos = _Obj("pos-1", StemNamesOC=[src_sn])
    src_sn.Owner = src_pos
    src = _allo(StemNameRA=src_sn)
    # Preview: owning POS absent from target.
    records = owned._plan_stem_name_ra_decision(src, _ctx(_target()), [])
    assert records[0].action == ReferenceAction.REPORT_DROPPED
    # Move: POS + stem name now present; refusal stands.
    tgt_sn = _Obj("sn-1")
    tgt_pos = _Obj("pos-1", StemNamesOC=[tgt_sn])
    ctx = _ctx(_target(pos_list=[tgt_pos]), records)
    new_allo = _allo()
    dropped = []
    owned._reproduce_stem_name_ra(src, new_allo, ctx, dropped)
    assert new_allo.StemNameRA is None
    assert [d.reason for d in dropped] == [records[0].reason]


# ---------------------------------------------------------------------------
# MsEnvPartOfSpeechRA / InflectionClassesRC: planned refusal never creates
# ---------------------------------------------------------------------------

def test_msenv_pos_planned_refusal_never_creates(monkeypatch):
    src_pos = _Obj("pos-1")
    src = _allo(MsEnvPartOfSpeechRA=src_pos)
    record = ReferenceDecisionRecord(
        owner_kind="MoAffixAllomorph", owner_guid="allo-1",
        field_name="MsEnvPartOfSpeechRA",
        action=ReferenceAction.REPORT_DROPPED, item_guid="pos-1",
        reason="target POS not present and could not be created")
    # Even though creation would now succeed, Move must not attempt it.
    monkeypatch.setattr(owned, "_resolve_target_pos_by_guid",
                        lambda *a, **k: None)
    monkeypatch.setattr(categories, "target_has_pos_create_infra",
                        lambda target: True)
    def _boom(*a, **k):
        raise AssertionError("create attempted for a planned refusal")
    monkeypatch.setattr(owned, "_resolve_or_create_msenv_pos", _boom)
    new_allo = _allo(MsEnvPartOfSpeechRA=None)
    dropped = []
    owned._reproduce_msenv_pos_ra(
        src, new_allo, _ctx(_target(), [record]), "tag", {}, dropped)
    assert new_allo.MsEnvPartOfSpeechRA is None
    assert [d.reason for d in dropped] == [record.reason]


def test_inflection_class_planned_refusal_never_creates(monkeypatch):
    src_class = _Obj("cls-1")
    src = _allo(InflectionClassesRC=[src_class])
    record = ReferenceDecisionRecord(
        owner_kind="MoAffixAllomorph", owner_guid="allo-1",
        field_name="InflectionClassesRC",
        action=ReferenceAction.REPORT_DROPPED, item_guid="cls-1",
        reason=owned._INFLCLASS_OUT_OF_CLOSURE_REASON)
    monkeypatch.setattr(categories, "resolve_target_inflection_class",
                        lambda target, guid: None)
    monkeypatch.setattr(categories, "can_create_inflection_class",
                        lambda *a, **k: True)
    def _boom(*a, **k):
        raise AssertionError("create attempted for a planned refusal")
    monkeypatch.setattr(owned, "_resolve_or_create_infl_class", _boom)
    new_allo = _allo(InflectionClassesRC=_Coll())
    dropped = []
    owned._reproduce_inflection_classes_rc(
        src, new_allo, _ctx(_target(), [record]), "tag", {}, dropped)
    assert list(new_allo.InflectionClassesRC) == []
    assert [d.reason for d in dropped] == [record.reason]


# ---------------------------------------------------------------------------
# APR gate: one decision core for both twins
# ---------------------------------------------------------------------------

def test_apr_member_gate_decision():
    a, b, c = _Obj("a"), _Obj("b"), _Obj("c")
    fields = [("FirstAllomorphRA", a), ("RestOfAllosRS", b),
              ("AllomorphsRS", b), ("AllomorphsRS", c)]
    all_present, missing = owned._decide_apr_members(fields, {"a": a, "c": c})
    assert not all_present
    # b missing once (first field wins), c present.
    assert [(f, m.Guid) for f, m in missing] == [("RestOfAllosRS", "b")]
    all_present, missing = owned._decide_apr_members(
        fields, {"a": a, "b": b, "c": c})
    assert all_present and missing == []
