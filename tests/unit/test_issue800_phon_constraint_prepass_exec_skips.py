"""Issue #800: PhFeatureConstraint pre-pass misses reach exec_skips / dropped."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    SkipReason,
)


def test_constraint_prepass_missing_featura_reaches_exec_skips():
    exec_skips: list = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    categories._report_phon_constraint_prepass_drop(
        None,
        rule_guid="rule-guid-1",
        constraint_guid="constr-guid-1",
        field_name="FeatureRA",
        reason="FsClosedFeature guid=feat-1 not in target",
        ctx=ctx,
    )
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.PHONOLOGICAL_RULES
    assert skip.source_guid == "rule-guid-1"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "FeatureRA" in skip.detail
    assert "constr-guid-1" in skip.detail


def test_constraint_prepass_create_failure_uses_dropped_list():
    dropped: list = []
    categories._report_phon_constraint_prepass_drop(
        dropped,
        rule_guid="rule-guid-2",
        constraint_guid="constr-guid-2",
        field_name="FeatConstraintsOS",
        reason="constraint could not be created: RuntimeError: guid collision",
        ctx=None,
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.owner_kind == "PhFeatureConstraint"
    assert rec.field_name == "FeatConstraintsOS"
    assert rec.owner_guid == "constr-guid-2"
    assert "guid collision" in rec.reason