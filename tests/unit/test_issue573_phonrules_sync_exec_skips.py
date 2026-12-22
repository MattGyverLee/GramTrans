"""Issue #573: PhonRules sync failure in _phon_rule_apply_body reaches exec_skips."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    SkipReason,
)


class _SrcRule:
    ClassName = "PhSegmentRule"
    Disabled = False


def _run_apply_body(*, dropped, ctx_overrides, rule_guid: str):
    new_rule = SimpleNamespace(Disabled=False)
    class_name = "PhSegmentRule"

    class _PhonRulesFail:
        def GetSyncableProperties(self, _obj):
            raise AttributeError("PhonRules surface missing on test double")

        def ApplySyncableProperties(self, *_a, **_k):
            return None

    source = type("S", (), {"PhonRules": _PhonRulesFail()})()
    target = MagicMock()
    target.Cache.DefaultAnalWs = "ws"
    ctx = SimpleNamespace(_dropped=dropped, **ctx_overrides)

    lcm_mock = MagicMock()
    with patch.dict("sys.modules", {"SIL": lcm_mock, "SIL.LCModel": lcm_mock}):
        categories._phon_rule_apply_body(
            _SrcRule(), new_rule, class_name, source, target,
            ws_mapping=None, tag="tag", src_guid=rule_guid,
            context=ctx, dropped=dropped,
        )


def test_phonrules_sync_failure_reaches_exec_skips_when_dropped_none():
    ctx_overrides = {"_exec_skips": []}
    _run_apply_body(dropped=None, ctx_overrides=ctx_overrides,
                    rule_guid="phon-sync-1")
    exec_skips = ctx_overrides["_exec_skips"]
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.PHONOLOGICAL_RULES
    assert skip.source_guid == "phon-sync-1"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "SyncableProperties" in skip.detail
    assert "PhonRules surface missing" in skip.detail


def test_phonrules_sync_failure_still_uses_dropped_list():
    dropped: list = []
    _run_apply_body(dropped=dropped, ctx_overrides={}, rule_guid="phon-sync-2")
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "SyncableProperties"
    assert rec.owner_kind == "PhSegmentRule"
    assert "PhonRules sync failed" in rec.reason