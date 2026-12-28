"""Issue #857: text GenresRC Add must read back after apply_genres wiring."""

from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import texts
from gramtrans.Lib.models import (
    GrammarCategory,
    ReferenceAction,
    ReferenceDecision,
    SkipReason,
    TextTransferPlan,
)


class _SilentNoopGenresRC:
    def __iter__(self):
        return iter(())

    def Add(self, item):  # noqa: ARG002
        return None


class _OkGenresRC:
    def __init__(self):
        self.items = []

    def __iter__(self):
        return iter(self.items)

    def Add(self, item):
        self.items.append(item)


def _plan_with_link(src_guid, tgt_item):
    src = SimpleNamespace(Name="Genre", Guid=src_guid, guid=src_guid)
    return TextTransferPlan(
        source_guid="text-g",
        title="T",
        genre_decisions=(
            ReferenceDecision(
                action=ReferenceAction.LINK,
                source_item=src,
                target_item=tgt_item,
            ),
        ),
    )


def test_apply_genres_silent_add_noop_reports_write_failed_drop(monkeypatch):
    tgt = SimpleNamespace(
        Guid="genre-tgt", guid="genre-tgt", Name="Fiction")
    monkeypatch.setattr(texts._references, "apply_reference", lambda *a, **k: tgt)
    monkeypatch.setattr(texts._references, "rebind_planned_link", lambda *a, **k: a[0])

    target_text = SimpleNamespace(GenresRC=_SilentNoopGenresRC())
    plan = _plan_with_link("gggggggg-0000-0000-0000-gggggggg", tgt)
    dropped: list = []

    texts._apply_genres(
        plan, object(), target_text, {}, None, None, None, dropped)

    assert len(dropped) == 1
    assert "WRITE_FAILED" in dropped[0].reason
    assert "GenresRC" in dropped[0].reason


def test_apply_genres_silent_add_noop_sinks_to_exec_skips(monkeypatch):
    tgt = SimpleNamespace(
        Guid="hhhhhhhh-0000-0000-0000-hhhhhhhh",
        guid="hhhhhhhh-0000-0000-0000-hhhhhhhh",
        Name="Fiction",
    )
    monkeypatch.setattr(texts._references, "apply_reference", lambda *a, **k: tgt)
    monkeypatch.setattr(texts._references, "rebind_planned_link", lambda *a, **k: a[0])

    target_text = SimpleNamespace(GenresRC=_SilentNoopGenresRC())
    plan = _plan_with_link("hhhhhhhh-0000-0000-0000-hhhhhhhh", tgt)
    exec_skips: list = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)

    texts._apply_genres(
        plan, object(), target_text, {}, None, None, None, None, ctx=ctx)

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "WRITE_FAILED" in sk.detail
    assert "GenresRC" in sk.detail


def test_apply_genres_successful_add_leaves_drop_list_empty(monkeypatch):
    tgt = SimpleNamespace(
        Guid="iiiiiiii-0000-0000-0000-iiiiiiii",
        guid="iiiiiiii-0000-0000-0000-iiiiiiii",
        Name="Fiction",
    )
    monkeypatch.setattr(texts._references, "apply_reference", lambda *a, **k: tgt)
    monkeypatch.setattr(texts._references, "rebind_planned_link", lambda *a, **k: a[0])

    genres_rc = _OkGenresRC()
    target_text = SimpleNamespace(GenresRC=genres_rc)
    plan = _plan_with_link("iiiiiiii-0000-0000-0000-iiiiiiii", tgt)
    dropped: list = []

    texts._apply_genres(
        plan, object(), target_text, {}, None, None, None, dropped)

    assert dropped == []
    assert genres_rc.items == [tgt]