"""Issue #796: Disabled flag copy failure in _phon_rule_apply_body reaches exec_skips."""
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

    @property
    def Disabled(self):
        return True


class _NewRule:
    @property
    def Disabled(self):
        return False

    @Disabled.setter
    def Disabled(self, value):
        raise TypeError("LCM rejected Disabled write on test double")


def _run_apply_body(*, dropped, ctx_overrides, rule_guid: str):
    new_rule = _NewRule()
    class_name = "PhSegmentRule"
    src_rule = _SrcRule()

    source = MagicMock()
    source.PhonRules.GetSyncableProperties.return_value = {"Name": {}}
    target = MagicMock()
    target.Cache.DefaultAnalWs = "ws"
    ctx = SimpleNamespace(_dropped=dropped, **ctx_overrides)

    lcm_mock = MagicMock()
    with patch.dict("sys.modules", {"SIL": lcm_mock, "SIL.LCModel": lcm_mock}):
        categories._phon_rule_apply_body(
            src_rule, new_rule, class_name, source, target,
            ws_mapping=None, tag="tag", src_guid=rule_guid,
            context=ctx, dropped=dropped,
        )


def test_disabled_copy_failure_reaches_exec_skips_when_dropped_none():
    ctx_overrides = {"_exec_skips": []}
    _run_apply_body(dropped=None, ctx_overrides=ctx_overrides,
                    rule_guid="phon-disabled-1")
    exec_skips = ctx_overrides["_exec_skips"]
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.PHONOLOGICAL_RULES
    assert skip.source_guid == "phon-disabled-1"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "Disabled" in skip.detail
    assert "Disabled copy failed" in skip.detail


def test_disabled_copy_failure_still_uses_dropped_list():
    dropped: list = []
    _run_apply_body(dropped=dropped, ctx_overrides={}, rule_guid="phon-disabled-2")
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "Disabled"
    assert rec.owner_kind == "PhSegmentRule"
    assert "Disabled copy failed" in rec.reason