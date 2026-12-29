"""Issue #853: AnalysesRS Add must read back and report failures."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import (
    AlignmentToken,
    AlignmentTokenKind,
    GrammarCategory,
    SkipReason,
)


class _SeqOk:
    def __init__(self):
        self.added = []

    def Add(self, ref):
        self.added.append(ref)

    def __len__(self):
        return len(self.added)


class _SeqSilentNoop:
    """Add returns without appending (silent LCM no-op shape)."""

    def Add(self, ref):
        return None

    def __len__(self):
        return 0


class _SeqRaises:
    def Add(self, ref):
        raise RuntimeError("Add rejected")

    def __len__(self):
        return 0


def _analysis_token(guid="analysis-guid"):
    return AlignmentToken(
        kind=AlignmentTokenKind.ANALYSIS,
        source_guid=guid,
        target_ref=None,
    )


def test_silent_add_noop_reports_write_failed():
    seg = SimpleNamespace(guid="seg-1", AnalysesRS=_SeqSilentNoop())
    ref = object()
    ctx = SimpleNamespace(_wf_analysis_map={"analysis-guid": ref})
    dropped = []

    wordforms.apply_alignment(seg, [_analysis_token()], ctx, dropped)

    assert len(dropped) == 1
    assert dropped[0].field_name == "AnalysesRS"
    assert dropped[0].reason.startswith("WRITE_FAILED:")
    assert "read-back" in dropped[0].reason


def test_add_exception_reports_write_failed():
    seg = SimpleNamespace(guid="seg-1", AnalysesRS=_SeqRaises())
    ref = object()
    ctx = SimpleNamespace(_wf_analysis_map={"analysis-guid": ref})
    dropped = []

    wordforms.apply_alignment(seg, [_analysis_token()], ctx, dropped)

    assert len(dropped) == 1
    assert "RuntimeError" in dropped[0].reason


def test_add_failure_without_collector_uses_exec_skips():
    seg = SimpleNamespace(guid="seg-1", AnalysesRS=_SeqSilentNoop())
    ref = object()
    exec_skips = []
    ctx = SimpleNamespace(
        _exec_skips=exec_skips,
        _wf_analysis_map={"analysis-guid": ref},
    )

    wordforms.apply_alignment(seg, [_analysis_token()], ctx, None)

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "WRITE_FAILED" in sk.detail


def test_successful_add_still_wires():
    seg = SimpleNamespace(guid="seg-1", AnalysesRS=_SeqOk())
    ref = object()
    ctx = SimpleNamespace(_wf_analysis_map={"analysis-guid": ref})
    dropped = []

    wordforms.apply_alignment(seg, [_analysis_token()], ctx, dropped)

    assert seg.AnalysesRS.added == [ref]
    assert dropped == []