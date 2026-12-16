"""Issue #325: apply_reference AttributeError/TypeError must emit a drop record."""

from types import SimpleNamespace

from gramtrans.Lib import owned
from gramtrans.Lib.models import ReferenceCardinality


def test_apply_reference_type_error_is_reported(monkeypatch):
    spec = SimpleNamespace(
        owner_class="LexSense",
        field_name="PublishIn",
        cardinality=ReferenceCardinality.COLLECTION,
    )
    item = SimpleNamespace(guid="x", Guid="x")
    src_child = SimpleNamespace(guid="s1", Guid="s1", PublishIn=[item])
    new_child = SimpleNamespace(PublishIn=SimpleNamespace(Add=lambda *_a: None))
    ctx = SimpleNamespace(target_handle=object(), source_handle=object(),
                          _ws_map=None)

    def _decide(*_a, **_k):
        from gramtrans.Lib.models import ReferenceAction, ReferenceDecision
        item = SimpleNamespace(guid="x")
        return ReferenceDecision(
            action=ReferenceAction.LINK, target_item=item, source_item=item)

    def _boom(*_a, **_k):
        raise TypeError("binding refused")

    monkeypatch.setattr(owned._references, "decide_reference", _decide)
    monkeypatch.setattr(owned._references, "apply_reference", _boom)
    dropped: list = []
    owned._apply_child_refs(
        (spec,), src_child, new_child, ctx, None, {}, dropped)
    assert len(dropped) == 1
    assert dropped[0].field_name == "PublishIn"
    assert "apply_reference failed: TypeError" in dropped[0].reason