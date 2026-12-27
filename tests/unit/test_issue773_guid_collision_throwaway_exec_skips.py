"""Issue #773: GUID-collision refusal reaches exec_skips with throwaway dropped=[]."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import categories
from gramtrans.Lib.models import GrammarCategory, SkipReason


def test_guid_collision_throwaway_dropped_routes_to_exec_skips():
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    problems = ["GUID abc (PhSequenceContext) cannot be reused"]

    result = categories._report_guid_collision_blocked(
        [], "rule-guid-0001", problems, context=ctx)

    assert result is None
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category is GrammarCategory.PHONOLOGICAL_RULES
    assert skip.source_guid == "rule-guid-0001"
    assert skip.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "issue #47" in skip.detail
    assert "structural_rebuild refused" in skip.detail


def test_guid_collision_prefers_context_dropped_over_throwaway_local():
    wired = []
    exec_skips = []
    ctx = SimpleNamespace(_dropped=wired, _exec_skips=exec_skips)
    problems = ["collision"]

    categories._report_guid_collision_blocked(
        [], "rule-guid", problems, context=ctx)

    assert len(wired) == 1
    assert exec_skips == []