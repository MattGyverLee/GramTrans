"""Issue #516: plan-time text scalar getter failures must reach exec_skips."""

from types import SimpleNamespace

from gramtrans.Lib import texts
from gramtrans.Lib.models import DroppedItemRecord, GrammarCategory, SkipReason


def _minimal_ctx():
    exec_skips = []
    return SimpleNamespace(_exec_skips=exec_skips), exec_skips


class _FakeText:
    def __init__(self, guid="src-guid"):
        self.guid = guid
        self.ContentsOA = None


def _stub_plan_deps(monkeypatch):
    monkeypatch.setattr(texts, "_decide_genres", lambda *a, **k: ())
    monkeypatch.setattr(texts, "_tags_by_begin_segment", lambda *a, **k: {})
    monkeypatch.setattr(texts, "_walk_paragraphs", lambda *a, **k: ())
    monkeypatch.setattr(texts, "_text_disposition", lambda *a, **k: (None, None))


def test_getname_failure_uses_exec_skips(monkeypatch):
    _stub_plan_deps(monkeypatch)
    ctx, exec_skips = _minimal_ctx()

    def boom(text):
        raise RuntimeError("GetName failed")

    source = SimpleNamespace(
        Texts=SimpleNamespace(
            GetAll=lambda: [_FakeText()],
            GetName=boom,
            GetAbbreviation=lambda t: "",
            GetIsTranslated=lambda t: False,
            GetSource=lambda t: "",
        ),
    )
    sel = SimpleNamespace(text_picks=())
    out = texts.plan_texts(sel, source, object(), ctx, {}, None)
    assert len(out) == 1
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "Name" in sk.detail
    assert "could not be read" in sk.detail


def test_getname_failure_appends_dropped_collector(monkeypatch):
    _stub_plan_deps(monkeypatch)

    def boom(text):
        raise ValueError("no name")

    source = SimpleNamespace(
        Texts=SimpleNamespace(
            GetAll=lambda: [_FakeText()],
            GetName=boom,
            GetAbbreviation=lambda t: "",
            GetIsTranslated=lambda t: False,
            GetSource=lambda t: "",
        ),
    )
    dropped: list = []
    sel = SimpleNamespace(text_picks=())
    texts.plan_texts(sel, source, object(), None, {}, dropped)
    assert len(dropped) == 1
    assert isinstance(dropped[0], DroppedItemRecord)
    assert dropped[0].field_name == "Name"


def test_successful_scalar_reads_no_skip(monkeypatch):
    _stub_plan_deps(monkeypatch)
    ctx, exec_skips = _minimal_ctx()
    source = SimpleNamespace(
        Texts=SimpleNamespace(
            GetAll=lambda: [_FakeText()],
            GetName=lambda t: "Title",
            GetAbbreviation=lambda t: "abbr",
            GetIsTranslated=lambda t: True,
            GetSource=lambda t: "citation",
        ),
    )
    sel = SimpleNamespace(text_picks=())
    out = texts.plan_texts(sel, source, object(), ctx, {}, None)
    assert len(out) == 1
    assert out[0].title == "Title"
    assert exec_skips == []


def test_getistranslated_failure_uses_exec_skips(monkeypatch):
    _stub_plan_deps(monkeypatch)
    ctx, exec_skips = _minimal_ctx()

    def boom(text):
        raise RuntimeError("flag read failed")

    source = SimpleNamespace(
        Texts=SimpleNamespace(
            GetAll=lambda: [_FakeText()],
            GetName=lambda t: "T",
            GetAbbreviation=lambda t: "",
            GetIsTranslated=boom,
            GetSource=lambda t: "",
        ),
    )
    sel = SimpleNamespace(text_picks=())
    texts.plan_texts(sel, source, object(), ctx, {}, None)
    assert len(exec_skips) == 1
    assert "IsTranslated" in exec_skips[0].detail


def test_contents_oa_read_failure_uses_exec_skips(monkeypatch):
    _stub_plan_deps(monkeypatch)
    ctx, exec_skips = _minimal_ctx()

    class _BrokenContents:
        @property
        def guid(self):
            raise RuntimeError("ContentsOA unreadable")

    text = _FakeText()
    text.ContentsOA = _BrokenContents()

    source = SimpleNamespace(
        Texts=SimpleNamespace(
            GetAll=lambda: [text],
            GetName=lambda t: "",
            GetAbbreviation=lambda t: "",
            GetIsTranslated=lambda t: False,
            GetSource=lambda t: "",
        ),
    )
    sel = SimpleNamespace(text_picks=())
    texts.plan_texts(sel, source, object(), ctx, {}, None)
    assert len(exec_skips) == 1
    assert "ContentsOA" in exec_skips[0].detail