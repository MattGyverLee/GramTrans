"""Issue #492: segment tag/note drops must not vanish without a drop collector."""

from types import SimpleNamespace

from gramtrans.Lib import texts
from gramtrans.Lib.models import GrammarCategory, SkipReason, SegmentPlan


def test_create_text_tag_failure_uses_exec_skips_when_no_collector():
    """_create_text_tag must land on ctx._exec_skips when Create/raw both fail."""

    seg_plan = SegmentPlan(source_guid="seg-g", baseline="hello")
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)

    texts._create_text_tag(
        object(), object(), object(), object(), None, seg_plan,
        dropped=None, ctx=ctx)

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "seg-g"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "TextTag.TagRA" in sk.detail


def test_segment_notes_use_exec_skips_when_no_collector():
    """Deferred segment notes must still surface on ctx._exec_skips."""

    seg_plan = SegmentPlan(source_guid="seg-n", baseline="x", notes=("note one",))
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)

    texts._apply_segment_notes(seg_plan, object(), dropped=None, ctx=ctx)

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert "Segment.NotesOS" in sk.detail
    assert "note one" in sk.detail