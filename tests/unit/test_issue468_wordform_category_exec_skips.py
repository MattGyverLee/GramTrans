"""Issue #468 -- CategoryRA resolve-or-report drops reach exec_skips without dropped."""
from __future__ import annotations

from types import SimpleNamespace

import test_issue146_preview_cache_picture_dedup as t146

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import GrammarCategory, ReferenceAction, SkipReason


def _setup(monkeypatch):
    fx = t146._thes_fixture()
    spec = t146._spec(fx)
    monkeypatch.setattr(wordforms, "_pos_spec", lambda: spec)
    return fx


def _analysis(pos):
    return SimpleNamespace(Guid="a1", guid="a1", CategoryRA=pos)


def test_missing_pos_exec_skips_when_no_drop_collector(monkeypatch):
    fx = _setup(monkeypatch)
    ctx = SimpleNamespace(_exec_skips=[])
    d = wordforms.resolve_or_report_category(
        _analysis(fx["C"]), fx["target"], t146._planning(), None, ctx=ctx,
        planned_pos_guids={"zzz"},
    )
    assert d.action == ReferenceAction.REPORT_DROPPED
    assert len(ctx._exec_skips) == 1
    sk = ctx._exec_skips[0]
    assert sk.category == GrammarCategory.TEXTS
    assert sk.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "CategoryRA" in sk.detail
    assert "part-of-speech" in sk.detail


def test_missing_pos_still_uses_drop_collector(monkeypatch):
    fx = _setup(monkeypatch)
    dropped: list = []
    d = wordforms.resolve_or_report_category(
        _analysis(fx["C"]), fx["target"], t146._planning(), dropped,
        planned_pos_guids={"zzz"},
    )
    assert d.action == ReferenceAction.REPORT_DROPPED
    assert len(dropped) == 1
    assert dropped[0].field_name == "CategoryRA"