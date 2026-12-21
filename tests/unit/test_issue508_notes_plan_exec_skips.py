"""Issue #508: plan-time segment note read failures must reach exec_skips."""

from types import SimpleNamespace

from gramtrans.Lib import texts
from gramtrans.Lib.models import DroppedItemRecord, GrammarCategory, SkipReason


def _minimal_ctx():
    exec_skips = []
    return SimpleNamespace(_exec_skips=exec_skips), exec_skips


def test_get_notes_failure_uses_exec_skips():
    ctx, exec_skips = _minimal_ctx()

    def boom(_seg):
        raise RuntimeError("notes unavailable")

    seg_ops = SimpleNamespace(GetNotes=boom)
    out = texts._capture_notes(
        SimpleNamespace(), seg_ops, object(), {}, frozenset(),
        seg_guid="seg-1", text_label="Story", dropped=None, ctx=ctx,
    )
    assert out == ()
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "seg-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "notes could not be read" in sk.detail


def test_get_notes_empty_no_skip():
    ctx, exec_skips = _minimal_ctx()
    seg_ops = SimpleNamespace(GetNotes=lambda _s: [])
    out = texts._capture_notes(
        SimpleNamespace(), seg_ops, object(), {}, frozenset(),
        seg_guid="seg-2", text_label="T", dropped=None, ctx=ctx,
    )
    assert out == ()
    assert exec_skips == []


def test_get_notes_failure_appends_dropped_collector():
    def boom(_seg):
        raise OSError("broken host")

    seg_ops = SimpleNamespace(GetNotes=boom)
    dropped: list = []
    texts._capture_notes(
        SimpleNamespace(), seg_ops, object(), {}, frozenset(),
        seg_guid="seg-3", text_label="Cap", dropped=dropped, ctx=None,
    )
    assert len(dropped) == 1
    assert isinstance(dropped[0], DroppedItemRecord)
    assert dropped[0].field_name == "Notes"
    assert "broken host" in dropped[0].reason