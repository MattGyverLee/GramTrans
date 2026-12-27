"""Issue #776: subsense lazy-import failures reach exec_skips with throwaway dropped=[]."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import owned
from gramtrans.Lib.models import GrammarCategory, DroppedItemRecord, SkipReason


def _src_sense():
    return SimpleNamespace(Guid="sub-1", Gloss="child")


def test_categories_import_reporter_throwaway_dropped_uses_exec_skips():
    throwaway: list = []
    exec_skips: list = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    owned._report_subsense_categories_import_failed(
        _src_sense(), "LexSense", throwaway, ctx)
    assert throwaway == []
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.SENSE
    assert sk.source_guid == "sub-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "categories import failed" in sk.detail


def test_pictures_import_reporter_throwaway_dropped_uses_exec_skips():
    throwaway: list = []
    exec_skips: list = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    owned._report_subsense_pictures_import_failed(
        _src_sense(), "LexSense", throwaway, ctx)
    assert throwaway == []
    assert len(exec_skips) == 1
    assert "pictures import failed" in exec_skips[0].detail


def test_categories_import_wired_dropped_takes_precedence():
    throwaway: list = []
    wired: list = []
    exec_skips: list = []
    ctx = SimpleNamespace(_dropped=wired, _exec_skips=exec_skips)
    owned._report_subsense_categories_import_failed(
        _src_sense(), "LexSense", throwaway, ctx)
    assert len(wired) == 1
    assert isinstance(wired[0], DroppedItemRecord)
    assert throwaway == []
    assert exec_skips == []