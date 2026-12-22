"""Issue #585: PhonRules Carrier B failure in _phon_rule_apply_body reaches exec_skips."""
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


def _run_apply_body(*, dropped, ctx_overrides, rule_guid: str,
                    carrier_side_effect):
    new_rule = SimpleNamespace(Disabled=False)
    class_name = "PhSegmentRule"

    class _PhonRulesOK:
        def GetSyncableProperties(self, _obj):
            return {}

        def ApplySyncableProperties(self, *_a, **_k):
            return None

    source = type("S", (), {"PhonRules": _PhonRulesOK()})()
    target = MagicMock()
    target.Cache.DefaultAnalWs = "ws"
    ctx = SimpleNamespace(_dropped=dropped, **ctx_overrides)

    lcm_mock = MagicMock()
    with patch.dict("sys.modules", {"SIL": lcm_mock, "SIL.LCModel": lcm_mock}):
        with patch(
            "gramtrans.Lib.residue.apply_carrier_b",
            MagicMock(side_effect=carrier_side_effect),
        ):
            categories._phon_rule_apply_body(
                _SrcRule(), new_rule, class_name, source, target,
                ws_mapping=None, tag="tag", src_guid=rule_guid,
                context=ctx, dropped=dropped,
            )


def test_phonrules_carrier_failure_reaches_exec_skips_when_dropped_none():
    ctx_overrides = {"_exec_skips": []}
    _run_apply_body(
        dropped=None,
        ctx_overrides=ctx_overrides,
        rule_guid="phon-carrier-1",
        carrier_side_effect=RuntimeError("residue writer down"),
    )
    exec_skips = ctx_overrides["_exec_skips"]
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.PHONOLOGICAL_RULES
    assert skip.source_guid == "phon-carrier-1"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "ImportResidue" in skip.detail
    assert "residue writer down" in skip.detail


def test_phonrules_carrier_failure_still_uses_dropped_list():
    dropped: list = []
    _run_apply_body(
        dropped=dropped,
        ctx_overrides={},
        rule_guid="phon-carrier-2",
        carrier_side_effect=TypeError("bad ws"),
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "ImportResidue"
    assert rec.owner_kind == "PhSegmentRule"
    assert "Carrier B residue stamp failed" in rec.reason