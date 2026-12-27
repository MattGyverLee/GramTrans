"""Issue #823: create-time rule RHS RC Add read-backs silent no-op."""

from __future__ import annotations

import sys
import types
from types import SimpleNamespace

import pytest

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    SkipReason,
    WSMapping,
)

# Reuse the phon-rule RC fakes from issue #52 (same wiring surface).
from tests.unit.test_052_phon_rule_rc_idempotency import (
    _Obj,
    _Project,
    _RHS,
    _Rule,
    _prf,
    lcm,
)


class _RejectingColl(list):
    def Add(self, item):
        raise TypeError("No method matches given arguments for Add")


class _NoOpAddColl(list):
    def Add(self, item):
        pass


def test_create_time_noop_add_reports_exec_skips(lcm, monkeypatch):
    cls10 = _Obj("cls-10", "MoInflClass", name="Class 10")
    tgt_prf = _prf("rf-10", cls10)
    target = _Project(rule_feats=[tgt_prf], objects=[cls10])
    src = _Rule(rhs_list=[_RHS("rhs-1", req=[_prf("rf-10", cls10)])])
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    new_rule = _Rule(src.guid)
    orig_create = categories._create_with_guid

    def _create(factory_iface, owner, guid, tgt):
        obj, ok = orig_create(factory_iface, owner, guid, tgt)
        if isinstance(obj, _RHS):
            obj.ReqRuleFeatsRC = _NoOpAddColl()
        return obj, ok

    monkeypatch.setattr(categories, "_create_with_guid", _create)
    categories._phon_rule_apply_body(
        src, new_rule, "PhRegularRule", _Project(), target,
        ws_mapping=WSMapping(entries=()), tag="t", src_guid=src.guid,
        context=ctx, dropped=None,
    )
    rhs = list(new_rule.RightHandSidesOS)[0]
    assert list(rhs.ReqRuleFeatsRC) == []
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.PHONOLOGICAL_RULES
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "ReqRuleFeatsRC" in sk.detail
    assert "read-back" in sk.detail.lower()


def test_create_time_raising_add_still_reports_dropped(lcm, monkeypatch):
    noun = _Obj("pos-n", "PartOfSpeech", name="Noun")
    target = _Project(poses=[noun])
    src = _Rule(rhs_list=[_RHS("rhs-1", poses=[_Obj("pos-n", "PartOfSpeech")])])
    dropped = []
    new_rule = _Rule(src.guid)
    orig_create = categories._create_with_guid

    def _create(factory_iface, owner, guid, tgt):
        obj, ok = orig_create(factory_iface, owner, guid, tgt)
        if isinstance(obj, _RHS):
            obj.InputPOSesRC = _RejectingColl()
        return obj, ok

    monkeypatch.setattr(categories, "_create_with_guid", _create)
    categories._phon_rule_apply_body(
        src, new_rule, "PhRegularRule", _Project(), target,
        ws_mapping=WSMapping(entries=()), tag="t", src_guid=src.guid,
        context=None, dropped=dropped,
    )
    assert len(dropped) == 1
    assert isinstance(dropped[0], DroppedItemRecord)
    assert dropped[0].field_name == "InputPOSesRC"
    assert "could not be added" in dropped[0].reason