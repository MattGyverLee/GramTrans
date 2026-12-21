"""Issue #569: MorphRules sync failure in adhoc_compound_rules reaches exec_skips."""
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


class _FakeAlloRule:
    def __init__(self, rule_guid: str) -> None:
        self.guid = rule_guid.lower()
        self.ClassName = "MoAlloAdhocProhib"
        self.FirstAllomorphRA = None
        self.RestOfAllosRS = ()


def _run_execute(monkeypatch, *, dropped, ctx_overrides, rule_guid: str):
    src_rule = _FakeAlloRule(rule_guid)
    new_rule = SimpleNamespace(RestOfAllosRS=SimpleNamespace(Add=lambda _m: None))

    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda obj: getattr(obj, "guid", ""))
    monkeypatch.setattr(
        categories, "_rules_enumerate_all", lambda _src: iter([src_rule]))
    monkeypatch.setattr(
        categories, "_rule_subclass_info",
        lambda _r: ("MoAlloAdhocProhib", object(), {}))
    monkeypatch.setattr(
        categories, "_create_with_guid",
        lambda *_a, **_k: (new_rule, False))
    monkeypatch.setattr(categories, "_copy_supplemental_scalars_ctx",
                        lambda *a, **k: None)
    monkeypatch.setattr(categories, "_wire_stratum", lambda *a, **k: None)

    class _MorphRulesFail:
        def GetSyncableProperties(self, _obj):
            raise AttributeError("MorphRules surface missing on test double")

        def ApplySyncableProperties(self, *_a, **_k):
            return None

    class _MorphData:
        AdhocCoProhibitionsOC = []

    class _Cache:
        LangProject = type("LP", (), {
            "MorphologicalDataOA": _MorphData(),
        })()
        DefaultAnalWs = "ws"

    source = type("S", (), {"MorphRules": _MorphRulesFail()})()
    target = type("T", (), {"Cache": _Cache(), "MorphRules": _MorphRulesFail()})()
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
    lcm_mock.ICmObject = lambda o: o
    with patch.dict("sys.modules", {"SIL": lcm_mock, "SIL.LCModel": lcm_mock}):
        categories.adhoc_compound_rules_execute_action(
            action, ctx, WSMapping(entries=()), "tag")


def test_morphrules_sync_failure_reaches_exec_skips_when_dropped_none(monkeypatch):
    ctx_overrides = {"_exec_skips": []}
    _run_execute(monkeypatch, dropped=None, ctx_overrides=ctx_overrides,
                 rule_guid="adhoc-sync-1")
    exec_skips = ctx_overrides["_exec_skips"]
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.ADHOC_COMPOUND_RULES
    assert skip.source_guid == "adhoc-sync-1"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "SyncableProperties" in skip.detail
    assert "MorphRules surface missing" in skip.detail


def test_morphrules_sync_failure_still_uses_dropped_list(monkeypatch):
    dropped: list = []
    _run_execute(monkeypatch, dropped=dropped, ctx_overrides={},
                 rule_guid="adhoc-sync-2")
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "SyncableProperties"
    assert rec.owner_kind == "MoAlloAdhocProhib"
    assert "MorphRules sync failed" in rec.reason