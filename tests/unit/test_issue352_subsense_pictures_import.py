"""Issue #352: sub-sense picture pass reports when pictures import fails."""

from types import SimpleNamespace

import gramtrans.Lib.categories as categories_mod

from gramtrans.Lib import owned
from gramtrans.Lib.models import DroppedItemRecord


def _src_sense():
    return SimpleNamespace(Guid="sub-pic-1", Gloss="child")


def _fail_import():
    raise ImportError("injected for #352")


def test_move_subsense_pictures_drop_on_import_failure(monkeypatch):
    dropped: list = []
    monkeypatch.setattr(owned, "_lazy_import_pictures", _fail_import)
    monkeypatch.setattr(categories_mod, "_apply_reference_fields", lambda *a, **k: None)
    monkeypatch.setattr(categories_mod, "_resolve_sense_appendixes", lambda *a, **k: None)
    monkeypatch.setattr(
        categories_mod, "_resolve_sense_thesaurus_items", lambda *a, **k: None)
    monkeypatch.setattr(
        categories_mod, "_report_dropped_sense_scope_gaps", lambda *a, **k: None)
    ctx = SimpleNamespace(target_handle=None, source_handle=None, _ws_map={})
    owned._apply_full_sense_reference_fields(
        "LexSense", _src_sense(), SimpleNamespace(), ctx, None, {}, dropped)
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.owner_guid == "sub-pic-1"
    assert rec.field_name == "PicturesOS"
    assert "pictures import failed" in rec.reason


def test_preview_subsense_pictures_drop_on_import_failure(monkeypatch):
    dropped: list = []
    monkeypatch.setattr(owned, "_lazy_import_pictures", _fail_import)
    monkeypatch.setattr(categories_mod, "_decide_reference_fields", lambda *a, **k: [])
    monkeypatch.setattr(categories_mod, "_resolve_sense_appendixes", lambda *a, **k: [])
    monkeypatch.setattr(
        categories_mod, "_resolve_sense_thesaurus_items", lambda *a, **k: [])
    monkeypatch.setattr(
        categories_mod, "_report_dropped_sense_scope_gaps", lambda *a, **k: None)
    ctx = SimpleNamespace(target_handle=None, source_handle=None)
    records = owned._plan_full_sense_reference_decisions(
        "LexSense", _src_sense(), ctx, {}, dropped)
    assert records == ()
    assert len(dropped) == 1
    assert dropped[0].field_name == "PicturesOS"
    assert "pictures import failed" in dropped[0].reason