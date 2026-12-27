"""Issue #798: PhSimpleContextBdry boundary-marker miss reaches drop/skip sinks."""
from __future__ import annotations

from gramtrans.Lib import categories
from gramtrans.Lib.models import GrammarCategory, SkipReason


def test_bdry_feature_structure_miss_emits_drop_record():
    dropped: list = []
    categories._report_dropped_bdry_feature_structure(
        dropped,
        "rule-guid-1",
        "cell-guid-1",
        "bdry-guid-1",
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert rec.owner_kind == "PhSimpleContextBdry"
    assert rec.field_name == "FeatureStructureRA"
    assert rec.owner_guid == "cell-guid-1"
    assert "boundary marker absent" in rec.reason


def test_bdry_feature_structure_miss_emits_exec_skip_without_drop_collector():
    exec_skips = []
    ctx = type("Ctx", (), {"_exec_skips": exec_skips})()
    categories._report_dropped_bdry_feature_structure(
        None,
        "rule-guid-1",
        "cell-guid-1",
        "bdry-guid-1",
        context=ctx,
    )
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.PHONOLOGICAL_RULES
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert skip.source_guid == "rule-guid-1"
    assert "bdry-guid-1" in skip.detail


def test_bdry_feature_structure_throwaway_dropped_still_reaches_exec_skips():
    """Move harness may pass throwaway dropped=[] while exec_skips is wired."""
    exec_skips = []
    ctx = type("Ctx", (), {"_exec_skips": exec_skips})()
    throwaway: list = []
    categories._report_dropped_bdry_feature_structure(
        throwaway,
        "rule-guid-2",
        "cell-guid-2",
        "bdry-guid-2",
        context=ctx,
    )
    assert len(throwaway) == 0
    assert len(exec_skips) == 1