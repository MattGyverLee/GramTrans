"""Issue #464 -- OVERWRITE preview reference decisions must surface drops on
``context._exec_skips`` when ``context._dropped`` is absent."""
from __future__ import annotations

import types

import gramtrans.Lib.categories as categories
import gramtrans.Lib.preview as preview
from gramtrans.Lib.models import DroppedItemRecord, GrammarCategory, SkipReason


def _fake_decide(owner_class, owner_guid, src_obj, target, resolver_cache, dropped,
                 skip_fields=(), source=None):
    dropped.append(DroppedItemRecord(
        owner_kind=owner_class,
        owner_guid=owner_guid,
        owner_label="owner",
        field_name="DoNotPublishInRC",
        item_name="lost-pub",
        item_guid="pub-guid",
        reason="synthetic drop for test",
    ))
    return ()


def test_overwrite_ref_flushes_drops_to_exec_skips_when_only_exec_skips_wired(
        monkeypatch):
    monkeypatch.setattr(categories, "_decide_reference_fields", _fake_decide)
    ctx = types.SimpleNamespace(_exec_skips=[])
    preview._overwrite_reference_decisions(
        "LexEntry", "entry-guid", object(), object(),
        preview._OVERWRITE_ENTRY_REF_FIELDS, context=ctx)
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "DoNotPublishInRC" in skip.detail
    assert skip.category == GrammarCategory.STEMS


def test_overwrite_ref_uses_wired_dropped_without_exec_skips_flush(monkeypatch):
    monkeypatch.setattr(categories, "_decide_reference_fields", _fake_decide)
    wired = []
    ctx = types.SimpleNamespace(_dropped=wired, _exec_skips=[])
    preview._overwrite_reference_decisions(
        "LexEntry", "entry-guid", object(), object(),
        preview._OVERWRITE_ENTRY_REF_FIELDS, context=ctx)
    assert len(wired) == 1
    assert not ctx._exec_skips


def test_overwrite_ref_throwaway_local_list_without_context(monkeypatch):
    seen_dropped = []

    def capture_dropped(*_a, **kw):
        seen_dropped.append(kw["dropped"])
        return ()

    monkeypatch.setattr(categories, "_decide_reference_fields", capture_dropped)
    preview._overwrite_reference_decisions(
        "LexEntry", "entry-guid", object(), object(),
        preview._OVERWRITE_ENTRY_REF_FIELDS)
    assert seen_dropped[0] == []