"""Issue #344: categories ImportError after apply_reference must drop, not swallow."""

import builtins
from types import SimpleNamespace

from gramtrans.Lib import owned
from gramtrans.Lib.models import ReferenceAction, ReferenceCardinality, ReferenceDecision


def _collection_case():
    spec = SimpleNamespace(
        owner_class="LexExampleSentence",
        field_name="PublishIn",
        cardinality=ReferenceCardinality.COLLECTION,
    )
    item = SimpleNamespace(guid="item-1", Guid="item-1")
    src_child = SimpleNamespace(guid="ex-1", Guid="ex-1", PublishIn=[item])
    coll = SimpleNamespace(Add=lambda *_a, **_k: None)
    new_child = SimpleNamespace(PublishIn=coll)
    ctx = SimpleNamespace(target_handle=object(), source_handle=object(),
                          _ws_map=None)
    return spec, item, src_child, new_child, ctx


def test_categories_import_failure_after_apply_reference_emits_drop(monkeypatch):
    spec, item, src_child, new_child, ctx = _collection_case()
    resolved = SimpleNamespace(guid="tgt-1", Guid="tgt-1")

    def _decide(*_a, **_k):
        return ReferenceDecision(
            action=ReferenceAction.LINK,
            target_item=resolved,
            source_item=item,
        )

    def _apply(*_a, **_k):
        return resolved

    real_import = builtins.__import__

    def _import_block_categories(name, globals=None, locals=None,
                                 fromlist=(), level=0):
        if level > 0 and fromlist and "categories" in fromlist:
            raise ImportError("categories unavailable")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", _import_block_categories)
    monkeypatch.setattr(owned._references, "decide_reference", _decide)
    monkeypatch.setattr(owned._references, "apply_reference", _apply)
    dropped: list = []
    owned._apply_child_refs(
        (spec,), src_child, new_child, ctx, None, {}, dropped)
    assert len(dropped) == 1
    rec = dropped[0]
    assert rec.field_name == "PublishIn"
    assert rec.item_guid == "item-1"
    assert "categories import failed" in rec.reason
    assert "reference collection" in rec.reason