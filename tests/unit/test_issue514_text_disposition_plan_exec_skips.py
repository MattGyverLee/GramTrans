"""Issue #514: plan-time target disposition read failures must reach exec_skips."""

from types import SimpleNamespace
from unittest.mock import patch

from gramtrans.Lib import texts
from gramtrans.Lib.models import DroppedItemRecord, GrammarCategory, ReferenceAction, SkipReason


def _minimal_ctx():
    exec_skips = []
    return SimpleNamespace(_exec_skips=exec_skips), exec_skips


class _FakeText:
    def __init__(self, guid="src-guid"):
        self.guid = guid


def test_text_disposition_getall_failure_uses_exec_skips():
    ctx, exec_skips = _minimal_ctx()

    def boom():
        raise RuntimeError("target GetAll failed")

    target = SimpleNamespace(Texts=SimpleNamespace(GetAll=boom))
    action, tgt = texts._text_disposition(
        target, "src-guid", "Title", dropped=None, ctx=ctx,
        text_guid="src-guid", text_label="Title")
    assert action == ReferenceAction.CREATE
    assert tgt is None
    assert len(exec_skips) == 1
    assert exec_skips[0].category is GrammarCategory.TEXTS
    assert "target text inventory" in exec_skips[0].detail


def test_text_disposition_find_failure_uses_exec_skips():
    ctx, exec_skips = _minimal_ctx()

    def find_fail(name):
        raise ValueError(f"Find broke for {name}")

    target = SimpleNamespace(
        Texts=SimpleNamespace(GetAll=lambda: [], Find=find_fail),
    )
    texts._text_disposition(
        target, "src-guid", "MyText", all_targets=[],
        dropped=None, ctx=ctx, text_guid="src-guid", text_label="MyText")
    assert len(exec_skips) == 1
    assert "Find" in exec_skips[0].detail
    assert "lookup by title failed" in exec_skips[0].detail


def test_plan_texts_target_getall_failure_reports_once(monkeypatch):
    """plan_texts pre-loads target inventory once (not per text)."""
    ctx, exec_skips = _minimal_ctx()
    monkeypatch.setattr(texts, "_decide_genres", lambda *a, **k: ())
    monkeypatch.setattr(texts, "_tags_by_begin_segment", lambda *a, **k: {})
    monkeypatch.setattr(texts, "_walk_paragraphs", lambda *a, **k: ())

    calls = {"n": 0}

    def target_getall():
        calls["n"] += 1
        raise RuntimeError("target GetAll failed")

    source = SimpleNamespace(
        Texts=SimpleNamespace(
            GetAll=lambda: [_FakeText(), _FakeText("other")],
            GetName=lambda t: "",
            GetAbbreviation=lambda t: "",
            GetIsTranslated=lambda t: False,
        ),
    )
    target = SimpleNamespace(Texts=SimpleNamespace(GetAll=target_getall))
    sel = SimpleNamespace(text_picks=())
    out = texts.plan_texts(sel, source, target, ctx, {}, None)
    assert len(out) == 2
    assert calls["n"] == 1
    assert len(exec_skips) == 1
    assert "disposition" in exec_skips[0].detail


def test_plan_texts_target_getall_failure_appends_dropped_collector(monkeypatch):
    monkeypatch.setattr(texts, "_decide_genres", lambda *a, **k: ())
    monkeypatch.setattr(texts, "_tags_by_begin_segment", lambda *a, **k: {})
    monkeypatch.setattr(texts, "_walk_paragraphs", lambda *a, **k: ())

    source = SimpleNamespace(
        Texts=SimpleNamespace(
            GetAll=lambda: [_FakeText()],
            GetName=lambda t: "",
            GetAbbreviation=lambda t: "",
            GetIsTranslated=lambda t: False,
        ),
    )
    def _target_getall_boom():
        raise RuntimeError("nope")

    target = SimpleNamespace(Texts=SimpleNamespace(GetAll=_target_getall_boom))
    dropped: list = []
    sel = SimpleNamespace(text_picks=())
    texts.plan_texts(sel, source, target, None, {}, dropped)
    assert len(dropped) == 1
    assert isinstance(dropped[0], DroppedItemRecord)
    assert dropped[0].field_name == "TextsOC"
    assert "disposition" in dropped[0].reason


def test_preloaded_target_inventory_no_extra_getall():
    def _should_not_call():
        raise AssertionError("should not call")

    target = SimpleNamespace(Texts=SimpleNamespace(GetAll=_should_not_call))
    existing = SimpleNamespace()
    with patch.object(texts, "_guid_str", side_effect=["match-guid", "match-guid"]):
        action, tgt_guid = texts._text_disposition(
            target, "match-guid", "", all_targets=[existing])
    assert action == ReferenceAction.UPDATE
    assert tgt_guid == "match-guid"