"""Issue #470: alignment token drops must not vanish without a sink."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import (
    AlignmentToken,
    AlignmentTokenKind,
    GrammarCategory,
    SkipReason,
)


class _Seq:
    def __init__(self):
        self.added = []

    def Add(self, ref):
        self.added.append(ref)

    def __len__(self):
        return len(self.added)


def test_unresolved_token_without_dropped_uses_exec_skips():
    seg = SimpleNamespace(AnalysesRS=_Seq())
    tok = AlignmentToken(
        kind=AlignmentTokenKind.ANALYSIS,
        source_guid="analysis-guid",
        target_ref=None,
    )
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips, _wf_analysis_map={})

    wordforms.apply_alignment(seg, [tok], ctx, None)

    assert len(seg.AnalysesRS.added) == 0
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "?"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "AnalysesRS" in sk.detail
    assert "alignment token had no copied target referent" in sk.detail


def test_unresolved_token_still_records_drop_when_collector_present():
    seg = SimpleNamespace(AnalysesRS=_Seq())
    tok = AlignmentToken(
        kind=AlignmentTokenKind.ANALYSIS,
        source_guid="analysis-guid",
        target_ref=None,
    )
    ctx = SimpleNamespace(_wf_analysis_map={})
    dropped = []

    wordforms.apply_alignment(seg, [tok], ctx, dropped)

    assert len(dropped) == 1
    assert dropped[0].field_name == "AnalysesRS"
    assert dropped[0].item_guid == "analysis-guid"