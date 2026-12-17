"""Issue #350: sub-sense reference pass reports when categories import fails."""

from types import SimpleNamespace

import pytest

from gramtrans.Lib import owned
from gramtrans.Lib.models import DroppedItemRecord


def _src_sense():
    return SimpleNamespace(Guid="sub-1", Gloss="child")


def _fail_import():
    raise ImportError("injected for #350")


def test_move_subsense_reference_pass_drop_on_categories_import_failure(monkeypatch):
    dropped: list = []
    monkeypatch.setattr(owned, "_lazy_import_categories", _fail_import)
    ctx = SimpleNamespace(target_handle=None, source_handle=None, _ws_map={})
    owned._apply_full_sense_reference_fields(
        "LexSense", _src_sense(), SimpleNamespace(), ctx, None, {}, dropped)
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.owner_guid == "sub-1"
    assert "categories import failed" in rec.reason


def test_preview_subsense_reference_pass_drop_on_categories_import_failure(monkeypatch):
    dropped: list = []
    monkeypatch.setattr(owned, "_lazy_import_categories", _fail_import)
    ctx = SimpleNamespace(target_handle=None, source_handle=None)
    records = owned._plan_full_sense_reference_decisions(
        "LexSense", _src_sense(), ctx, {}, dropped)
    assert records == ()
    assert len(dropped) == 1
    assert "categories import failed" in dropped[0].reason