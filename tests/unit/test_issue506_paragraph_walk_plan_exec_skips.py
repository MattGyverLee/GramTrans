"""Issue #506: plan-time paragraph/segment enumeration failures must reach exec_skips."""

from types import SimpleNamespace

from gramtrans.Lib import texts
from gramtrans.Lib.models import GrammarCategory, SkipReason


def _minimal_ctx():
    exec_skips = []
    return SimpleNamespace(_exec_skips=exec_skips), exec_skips


def test_paragraph_read_failure_uses_exec_skips():
    ctx, exec_skips = _minimal_ctx()

    def boom(*_a, **_k):
        raise RuntimeError("no paragraphs")

    source = SimpleNamespace(
        Texts=SimpleNamespace(GetParagraphs=boom),
        Paragraphs=SimpleNamespace(GetAll=boom),
    )
    out = texts._walk_paragraphs(
        SimpleNamespace(), source, object(), ctx, {}, set(), {},
        dropped=None, text_guid="txt-1", text_label="Story",
    )
    assert out == ()
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "txt-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "paragraphs could not be read" in sk.detail


def test_paragraph_read_fallback_ok_no_skip():
    ctx, exec_skips = _minimal_ctx()
    para = SimpleNamespace(guid="p1", Guid="p1")

    def primary_boom(*_a, **_k):
        raise RuntimeError("GetParagraphs missing")

    source = SimpleNamespace(
        Texts=SimpleNamespace(GetParagraphs=primary_boom),
        Paragraphs=SimpleNamespace(GetAll=lambda _t: [para]),
        Segments=None,
    )
    monkeypatch_ws = {}

    out = texts._walk_paragraphs(
        SimpleNamespace(), source, object(), ctx, monkeypatch_ws, set(), {},
        dropped=None, text_guid="txt-2", text_label="T",
    )
    assert len(out) == 1
    assert exec_skips == []


def test_segment_read_failure_uses_exec_skips(monkeypatch):
    ctx, exec_skips = _minimal_ctx()
    para = SimpleNamespace(guid="p1", Guid="p1")
    source = SimpleNamespace(
        Texts=SimpleNamespace(GetParagraphs=lambda _t: [para]),
        Paragraphs=SimpleNamespace(GetText=lambda *_a: ""),
        Segments=SimpleNamespace(GetAll=lambda *_a: (_ for _ in ()).throw(
            ValueError("seg list gone"))),
    )

    def empty_analyses(*_a, **_k):
        return ()

    monkeypatch.setattr(texts, "capture_per_ws", lambda *_a, **_k: {})
    monkeypatch.setattr(texts, "capture_vernacular", lambda *_a, **_k: ())
    import gramtrans.Lib.wordforms as wf
    monkeypatch.setattr(wf, "plan_analyses", empty_analyses)
    monkeypatch.setattr(wf, "plan_alignment", lambda *_a, **_k: ())

    out = texts._walk_paragraphs(
        SimpleNamespace(), source, object(), ctx, {}, set(), {},
        dropped=None, text_guid="txt-3", text_label="Cap",
    )
    assert len(out) == 1
    assert out[0].segments == ()
    assert len(exec_skips) == 1
    assert "segments could not be read" in exec_skips[0].detail


def test_paragraph_read_failure_appends_dropped_collector():
    def boom(*_a, **_k):
        raise OSError("broken host")

    source = SimpleNamespace(
        Texts=SimpleNamespace(GetParagraphs=boom),
        Paragraphs=SimpleNamespace(GetAll=boom),
    )
    dropped: list = []
    texts._walk_paragraphs(
        SimpleNamespace(), source, object(), SimpleNamespace(),
        {}, set(), {}, dropped=dropped, text_guid="txt-4", text_label="X",
    )
    assert len(dropped) == 1
    assert dropped[0].field_name == "Paragraphs"
    assert "broken host" in dropped[0].reason