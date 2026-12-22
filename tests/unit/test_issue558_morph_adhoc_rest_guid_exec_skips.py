"""Issue #558: unreadable RestOfMorphsRS member GUID reaches exec_skips."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    PlannedAction,
    SkipReason,
    WSMapping,
)


class _FakeRestMsa:
    """RestOfMorphsRS member whose Guid cannot be read via ICmObject."""


class _FakeMorphRule:
    def __init__(self, rule_guid: str) -> None:
        self.guid = rule_guid.lower()
        self.ClassName = "MoMorphAdhocProhib"
        self.FirstMorphemeRA = None
        self.RestOfMorphsRS = (_FakeRestMsa(),)


def _run_execute(monkeypatch, *, dropped, ctx_overrides, rule_guid: str):
    src_rule = _FakeMorphRule(rule_guid)
    new_rule = SimpleNamespace(RestOfMorphsRS=MagicMock())

    monkeypatch.setattr(
        categories, "_rules_enumerate_all", lambda _src: iter([src_rule]))
    monkeypatch.setattr(
        categories, "_rule_subclass_info",
        lambda _r: ("MoMorphAdhocProhib", object(), {}))
    monkeypatch.setattr(
        categories, "_create_with_guid",
        lambda *_a, **_k: (new_rule, False))
    monkeypatch.setattr(categories, "_copy_supplemental_scalars_ctx",
                        lambda *a, **k: None)
    monkeypatch.setattr(categories, "_wire_stratum", lambda *a, **k: None)
    monkeypatch.setattr(categories, "_iter_all_msas", lambda _t: iter(()))
    monkeypatch.setattr(categories, "_find_target_obj_by_guid", lambda *_a: None)

    class _MorphRules:
        def GetSyncableProperties(self, _obj):
            return {}

        def ApplySyncableProperties(self, *_a, **_k):
            return None

    class _MorphData:
        AdhocCoProhibitionsOC = []

    class _Cache:
        DefaultAnalWs = 1
        LangProject = type("LP", (), {
            "MorphologicalDataOA": _MorphData(),
        })()

    source = type("S", (), {"MorphRules": _MorphRules()})()
    target = type("T", (), {"Cache": _Cache(), "MorphRules": _MorphRules()})()
    ctx = SimpleNamespace(
        source_handle=source,
        target_handle=target,
        _dropped=dropped,
        **ctx_overrides,
    )
    action = PlannedAction(
        category=GrammarCategory.ADHOC_COMPOUND_RULES,
        source_guid=rule_guid,
        intended_target_guid=rule_guid,
        summary="t",
    )

    lcm_mock = MagicMock()

    def _icm_raises(_obj):
        raise AttributeError("Guid unavailable on morpheme proxy")

    lcm_mock.ICmObject = _icm_raises
    with patch.dict("sys.modules", {"SIL": lcm_mock, "SIL.LCModel": lcm_mock}):
        categories.adhoc_compound_rules_execute_action(
            action, ctx, WSMapping(entries=()), "tag")


def test_unreadable_rest_morph_guid_reaches_exec_skips_when_dropped_none(monkeypatch):
    ctx_overrides = {"_exec_skips": []}
    _run_execute(monkeypatch, dropped=None, ctx_overrides=ctx_overrides,
                 rule_guid="adhoc-morph-rest-1")
    exec_skips = ctx_overrides["_exec_skips"]
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.ADHOC_COMPOUND_RULES
    assert skip.source_guid == "adhoc-morph-rest-1"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "RestOfMorphsRS" in skip.detail
    assert "Guid unavailable" in skip.detail


def test_unreadable_rest_morph_guid_still_uses_dropped_list(monkeypatch):
    dropped: list = []
    _run_execute(monkeypatch, dropped=dropped, ctx_overrides={},
                 rule_guid="adhoc-morph-rest-2")
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "RestOfMorphsRS"
    assert rec.owner_kind == "MoMorphAdhocProhib"