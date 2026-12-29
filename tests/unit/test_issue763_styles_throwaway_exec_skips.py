"""Issue #763: style drops reach exec_skips when dropped is throwaway [].

Phase 2 (#311) creates missing user styles instead of dropping them, so the
style drop that must reach exec_skips is now a divergent same-name
definition kept under LINK.
"""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib.models import GrammarCategory, SkipReason
from gramtrans.Lib.styles import (
    plan_user_styles,
    report_missing_named_styles_in_tss,
)
from tests.unit.test_issue311_user_styles import (
    _FakeProject,
    _FakeStyle,
    _FakeTss,
)


def test_user_styles_throwaway_list_reaches_exec_skips():
    source = _FakeProject([_FakeStyle("MyCustomGloss", built_in=False, Type=1)])
    target = _FakeProject([_FakeStyle("MyCustomGloss", built_in=False, Type=0)])
    ctx = SimpleNamespace(_exec_skips=[])
    throwaway: list = []
    plan_user_styles(source, target, throwaway, context=ctx)
    assert throwaway == []
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category == GrammarCategory.ENTRY
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "StylesOC" in skip.detail
    assert "MyCustomGloss" in skip.detail


def test_named_style_in_tss_throwaway_list_reaches_exec_skips():
    target = _FakeProject(["Normal"])
    ctx = SimpleNamespace(_exec_skips=[])
    throwaway: list = []
    report_missing_named_styles_in_tss(
        _FakeTss(),
        target,
        owner_kind="LexEntryRef",
        owner_guid="ref-guid",
        owner_label="Complex Form",
        field_name="Summary",
        dropped=throwaway,
        context=ctx,
    )
    assert throwaway == []
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category == GrammarCategory.ENTRY
    assert "MissingStyle" in skip.detail
